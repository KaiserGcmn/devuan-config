/*
 * lock_anim.h: plays an animated lock background. Shared by saver-lock-plain
 * and auth_x11_plain.
 *
 * "dwm-wallpaper lock FILE.gif" stores the animation inside the background
 * PNG, in private chunks of type "frAm" after the picture: the time the frame
 * is shown (milliseconds, 32 bit big-endian), then the frame as a JPEG, blurred
 * and dimmed already. Programs that do not know the chunks see a normal PNG.
 *
 * Both programs pick the frame from the monotonic clock, so the panel always
 * shows the same frame as the screen around it without talking to it. A
 * damaged file is reported and the still picture is used instead.
 */
#ifndef LOCK_ANIM_H
#define LOCK_ANIM_H

#include <cairo.h>
#include <math.h>
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include <jpeglib.h>

#include "lock_common.h"

#define LOCK_ANIM_MAX_BYTES (128L * 1024 * 1024)

struct LockAnimFrame {
  const unsigned char *jpeg;
  unsigned long size;
  double end; /* milliseconds from the start of the loop */
};

struct LockAnim {
  unsigned char *data;
  struct LockAnimFrame *frames;
  int count;
  /* The frame on screen and the next one, which is decoded ahead of time. */
  cairo_surface_t *slot[2];
  int held[2], replace;
};

static inline void LockAnimClose(struct LockAnim *a) {
  if (!a) return;
  for (int i = 0; i < 2; ++i) {
    if (a->slot[i]) cairo_surface_destroy(a->slot[i]);
  }
  free(a->frames);
  free(a->data);
  free(a);
}

static inline unsigned long LockAnimU32(const unsigned char *p) {
  return (unsigned long)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3];
}

static inline unsigned char *LockAnimRead(const char *path, size_t *size) {
  FILE *f = fopen(path, "rbe");
  if (!f) return NULL;
  struct stat st;
  unsigned char *data = NULL;
  if (fstat(fileno(f), &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 8 &&
      st.st_size <= LOCK_ANIM_MAX_BYTES && (data = malloc(st.st_size))) {
    *size = fread(data, 1, st.st_size, f);
  }
  fclose(f);
  return data;
}

/* The animation of the lock background, or NULL when it is a still picture. */
static inline struct LockAnim *LockAnimOpen(void) {
  const char *path = access(LOCK_BACKGROUND, R_OK) == 0 ? LOCK_BACKGROUND
                                                        : LOGIN_BACKGROUND;
  struct LockAnim *a = LockIsBlack() ? NULL : calloc(1, sizeof *a);
  size_t size = 0;
  if (!a) return NULL;
  a->held[0] = a->held[1] = -1;
  a->data = LockAnimRead(path, &size);
  if (!a->data || size < 8 || memcmp(a->data, "\x89PNG\r\n\x1a\n", 8) != 0) {
    LockAnimClose(a);
    return NULL;
  }
  double end = 0;
  int room = 0;
  /* A chunk: length, type, data, checksum. */
  for (size_t at = 8; size - at >= 12;) {
    size_t length = LockAnimU32(a->data + at);
    if (length > size - at - 12) break;
    const unsigned char *type = a->data + at + 4, *body = type + 4;
    if (memcmp(type, "frAm", 4) == 0 && length > 4) {
      if (a->count == room) {
        room = room ? room * 2 : 64;
        struct LockAnimFrame *more =
            realloc(a->frames, room * sizeof *more);
        if (!more) break;
        a->frames = more;
      }
      unsigned long shown = LockAnimU32(body);
      end += shown < 10 ? 10 : shown > 60000 ? 60000 : shown;
      a->frames[a->count++] = (struct LockAnimFrame){body + 4, length - 4, end};
    }
    at += 12 + length;
  }
  if (a->count < 2) {
    LockAnimClose(a);
    return NULL;
  }
  return a;
}

/* The frame to show at `now` (CLOCK_MONOTONIC seconds) and until when. */
static inline int LockAnimAt(const struct LockAnim *a, double now,
                             double *until) {
  double total = a->frames[a->count - 1].end, ms = now * 1000;
  double start = floor(ms / total) * total;
  int i = 0;
  while (i < a->count - 1 && ms - start >= a->frames[i].end) ++i;
  *until = (start + a->frames[i].end) / 1000;
  return i;
}

struct LockAnimError {
  struct jpeg_error_mgr base;
  jmp_buf jump;
};

static void LockAnimFail(j_common_ptr c) {
  c->err->output_message(c);
  longjmp(((struct LockAnimError *)c->err)->jump, 1);
}

static inline int LockAnimDecode(const struct LockAnimFrame *f,
                                 cairo_surface_t **slot) {
  struct jpeg_decompress_struct c;
  struct LockAnimError error;
  memset(&c, 0, sizeof c);
  c.err = jpeg_std_error(&error.base);
  error.base.error_exit = LockAnimFail;
  if (setjmp(error.jump)) {
    jpeg_destroy_decompress(&c);
    return 0;
  }
  jpeg_create_decompress(&c);
  jpeg_mem_src(&c, f->jpeg, f->size);
  jpeg_read_header(&c, TRUE);
  c.out_color_space = JCS_EXT_BGRX; /* CAIRO_FORMAT_RGB24 */
  jpeg_start_decompress(&c);
  int w = c.output_width, h = c.output_height;
  if (!*slot || cairo_image_surface_get_width(*slot) != w ||
      cairo_image_surface_get_height(*slot) != h) {
    if (*slot) cairo_surface_destroy(*slot);
    *slot = cairo_image_surface_create(CAIRO_FORMAT_RGB24, w, h);
  }
  cairo_surface_flush(*slot);
  unsigned char *pixels = cairo_image_surface_get_data(*slot);
  int stride = cairo_image_surface_get_stride(*slot);
  int good = pixels != NULL;
  while (good && c.output_scanline < c.output_height) {
    JSAMPROW row = pixels + (size_t)stride * c.output_scanline;
    jpeg_read_scanlines(&c, &row, 1);
  }
  if (good) {
    jpeg_finish_decompress(&c);
    cairo_surface_mark_dirty(*slot);
    good = error.base.num_warnings == 0;
  }
  jpeg_destroy_decompress(&c);
  return good;
}

/* Frame i, or NULL when it is damaged (close the animation then). */
static inline cairo_surface_t *LockAnimGet(struct LockAnim *a, int i) {
  for (int k = 0; k < 2; ++k) {
    if (a->held[k] == i) return a->slot[k];
  }
  int k = a->replace;
  a->held[k] = -1;
  if (!LockAnimDecode(&a->frames[i], &a->slot[k])) {
    fprintf(stderr, "lock background: frame %d is damaged, showing the still "
                    "picture\n", i);
    return NULL;
  }
  a->held[k] = i;
  a->replace = !k;
  return a->slot[k];
}

#endif
