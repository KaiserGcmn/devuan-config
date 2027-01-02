/*
 * lock_glass.h: the column of the lock screen, frosted glass over the picture.
 * Shared by saver-lock-plain and auth_x11_plain.
 *
 * The picture behind the column is blurred on a coarse grid, one node every
 * GLASS_CELL pixels, and darkened there; the pixels between the nodes are
 * interpolated, with an ordered dither against visible steps in the dark
 * gradients. A pixel depends only on the picture and on its place on the
 * monitor, so the password panel matches the screen below it exactly.
 *
 * With an animated background the glass follows every second frame
 * (LockGlassFrame), and only the rows that differ are drawn and sent to the X
 * server. The nodes are kept in halves of a level, so noise changes nothing.
 */
#ifndef LOCK_GLASS_H
#define LOCK_GLASS_H

#include <stdint.h>
#include <stdlib.h>

#include "lock_common.h"

#define GLASS_CELL 16
#define GLASS_NODES (COLUMN_W / GLASS_CELL + 1)
#define GLASS_REACH 6     /* of the blur, in cells */
#define GLASS_SIGMA 2.375 /* 38 pixels */
#define GLASS_COLOUR 1.35

struct LockGlass {
  int x, y, w, h, mw, mh; /* the part shown, and its monitor */
  int rows;               /* of nodes */
  int frame;              /* of the animation, counted from 1, that it was made of */
  uint16_t *nodes, *fresh; /* rows * GLASS_NODES * 3, in 1/256 of a level */
  float *work;
  cairo_surface_t *image, *server;
};

static inline void LockGlassFree(struct LockGlass *g) {
  free(g->nodes);
  free(g->fresh);
  free(g->work);
  if (g->image) cairo_surface_destroy(g->image);
  if (g->server) cairo_surface_destroy(g->server);
  memset(g, 0, sizeof *g);
}

/* Dark colours keep their proportions; bright ones are held back, so that the
 * text stays readable over a white picture. */
static inline double LockGlassTone(double v) {
  return 6 + 110 * (1 - exp(-v * 0.34 / 110));
}

/* Where the samples of a cell lie in the picture (4 of them along one axis). */
static inline void LockGlassSamples(int *at, int cells, int monitor,
                                    double scaled, int size) {
  for (int i = 0; i < cells * 4; ++i) {
    double s = ((i / 4) - GLASS_REACH) * GLASS_CELL + (i % 4) * 4 - 6;
    s = CLAMP(s, 0, monitor - 1); /* the edge of the screen goes on */
    int p = (int)((s + (scaled - monitor) / 2) * size / scaled);
    at[i] = CLAMP(p, 0, size - 1);
  }
}

/* The animation frame behind the glass while frame i is on screen. */
static inline int LockGlassFrame(int i) { return i & ~1; }

/* A level in 1/256, rounded to halves. */
static inline uint16_t LockGlassNode(double v, double shade) {
  return (uint16_t)(LockGlassTone(v) * shade * 2 + 0.5) * 128;
}

/* The glass is a little darker towards the bottom. */
static inline double LockGlassShade(const struct LockGlass *g, int row) {
  return 1 - 0.22 * CLAMP((double)row * GLASS_CELL / g->mh, 0, 1);
}

/* The nodes for this picture, into g->fresh. */
static inline void LockGlassNodes(struct LockGlass *g, cairo_surface_t *img) {
  const int wide = GLASS_NODES + 2 * GLASS_REACH, high = g->rows + 2 * GLASS_REACH;
  float *cells = g->work, *across = cells + wide * high * 3;
  float kernel[2 * GLASS_REACH + 1], sum = 0;
  const unsigned char *pixels = NULL;
  int pw = 0, ph = 0, stride = 0;
  if (img && cairo_surface_status(img) == CAIRO_STATUS_SUCCESS &&
      (cairo_image_surface_get_format(img) == CAIRO_FORMAT_RGB24 ||
       cairo_image_surface_get_format(img) == CAIRO_FORMAT_ARGB32)) {
    cairo_surface_flush(img);
    pixels = cairo_image_surface_get_data(img);
    pw = cairo_image_surface_get_width(img);
    ph = cairo_image_surface_get_height(img);
    stride = cairo_image_surface_get_stride(img);
  }
  if (!pixels || pw < 1 || ph < 1) {
    for (int i = 0; i < g->rows * GLASS_NODES * 3; ++i) {
      g->fresh[i] = LockGlassNode(0, LockGlassShade(g, i / (GLASS_NODES * 3)));
    }
    return;
  }
  /* As in LockPaintBackground: scaled to cover the monitor and centred. */
  double s = fmax((double)g->mw / pw, (double)g->mh / ph);
  int *sx = malloc((wide + high) * 4 * sizeof *sx), *sy = sx + wide * 4;
  if (!sx) return;
  LockGlassSamples(sx, wide, g->mw, fmax(1, round(pw * s)), pw);
  LockGlassSamples(sy, high, g->mh, fmax(1, round(ph * s)), ph);
  for (int j = 0; j < high; ++j) {
    for (int i = 0; i < wide; ++i) {
      int b = 0, gr = 0, r = 0;
      for (int k = 0; k < 4; ++k) {
        const unsigned char *row = pixels + (size_t)stride * sy[j * 4 + k];
        for (int m = 0; m < 4; ++m) {
          const unsigned char *p = row + 4 * sx[i * 4 + m];
          b += p[0];
          gr += p[1];
          r += p[2];
        }
      }
      float *c = cells + (j * wide + i) * 3;
      c[0] = b / 16.0f;
      c[1] = gr / 16.0f;
      c[2] = r / 16.0f;
    }
  }
  free(sx);
  for (int k = 0; k <= 2 * GLASS_REACH; ++k) {
    double d = k - GLASS_REACH;
    sum += kernel[k] = exp(-d * d / (2 * GLASS_SIGMA * GLASS_SIGMA));
  }
  for (int j = 0; j < high; ++j) {
    for (int i = 0; i < GLASS_NODES * 3; ++i) {
      float v = 0;
      for (int k = 0; k <= 2 * GLASS_REACH; ++k) {
        v += kernel[k] * cells[j * wide * 3 + i + k * 3];
      }
      across[j * GLASS_NODES * 3 + i] = v / sum;
    }
  }
  for (int j = 0; j < g->rows; ++j) {
    double shade = LockGlassShade(g, j);
    for (int i = 0; i < GLASS_NODES; ++i) {
      float v[3] = {0, 0, 0};
      for (int k = 0; k <= 2 * GLASS_REACH; ++k) {
        for (int c = 0; c < 3; ++c) {
          v[c] += kernel[k] * across[((j + k) * GLASS_NODES + i) * 3 + c];
        }
      }
      /* The blur mixes the colours to grey; this gives some of them back. */
      double grey = (v[0] + v[1] + v[2]) / 3;
      for (int c = 0; c < 3; ++c) {
        double full = (grey + (v[c] - grey) * GLASS_COLOUR) / sum;
        g->fresh[(j * GLASS_NODES + i) * 3 + c] = LockGlassNode(CLAMP(full, 0, 255), shade);
      }
    }
  }
}

/* Rows from..to-1 of the part shown, from g->nodes. */
__attribute__((optimize("O3"))) static void LockGlassRows(struct LockGlass *g, int from, int to) {
  static const unsigned char bayer[8][8] = {
      {0, 32, 8, 40, 2, 34, 10, 42},   {48, 16, 56, 24, 50, 18, 58, 26},
      {12, 44, 4, 36, 14, 46, 6, 38},  {60, 28, 52, 20, 62, 30, 54, 22},
      {3, 35, 11, 43, 1, 33, 9, 41},   {51, 19, 59, 27, 49, 17, 57, 25},
      {15, 47, 7, 39, 13, 45, 5, 37},  {63, 31, 55, 23, 61, 29, 53, 21}};
  cairo_surface_flush(g->image);
  unsigned char *data = cairo_image_surface_get_data(g->image);
  int stride = cairo_image_surface_get_stride(g->image);
  for (int row = from; row < to; ++row) {
    int y = g->y + row, down = y % GLASS_CELL;
    const uint16_t *a = g->nodes + (y / GLASS_CELL) * GLASS_NODES * 3;
    const uint16_t *b = a + GLASS_NODES * 3;
    unsigned line[GLASS_NODES * 3];
    for (int i = 0; i < GLASS_NODES * 3; ++i) {
      line[i] = a[i] * (GLASS_CELL - down) + b[i] * down;
    }
    uint32_t *out = (uint32_t *)(data + (size_t)stride * row) - g->x;
    unsigned dither[GLASS_CELL];
    for (int k = 0; k < GLASS_CELL; ++k) {
      dither[k] = bayer[y & 7][k & 7] * 1024u + 512;
    }
    for (int x = g->x; x < g->x + g->w;) {
      const unsigned *n = line + (x / GLASS_CELL) * 3;
      int k = x % GLASS_CELL, end = MIN(GLASS_CELL, k + g->x + g->w - x);
      unsigned b0 = n[0] * GLASS_CELL, b1 = n[3] - n[0];
      unsigned g0 = n[1] * GLASS_CELL, g1 = n[4] - n[1];
      unsigned r0 = n[2] * GLASS_CELL, r1 = n[5] - n[2];
      uint32_t *cell = out + x - k;
      x += end - k;
      for (; k < end; ++k) {
        cell[k] = (b0 + b1 * k + dither[k]) >> 16 |
                  (g0 + g1 * k + dither[k]) >> 16 << 8 |
                  (r0 + r1 * k + dither[k]) >> 16 << 16;
      }
    }
  }
  cairo_surface_mark_dirty_rectangle(g->image, 0, from, g->w, to - from);
}

/* Plain black in place of the glass. A new pixmap holds whatever was in that memory, such
 * as an old picture of the desktop: on a locked screen no part may stay unpainted. */
static inline void LockPaintNoGlass(cairo_t *cr, int w, int h) {
  cairo_save(cr);
  cairo_set_operator(cr, CAIRO_OPERATOR_SOURCE);
  cairo_set_source_rgb(cr, 0, 0, 0);
  cairo_rectangle(cr, 0, 0, w, h);
  cairo_fill(cr);
  cairo_restore(cr);
}

/* Paint the column over the background. The surface is w x h pixels, its top
 * left corner is at (ox, oy) of a monitor of mw x mh pixels. */
static inline void LockPaintGlass(struct LockGlass *g, cairo_t *cr,
                                  cairo_surface_t *img, int frame, int mw, int mh,
                                  int ox, int oy, int w, int h) {
  int from = 0, to = 0;
  w = MIN(w, COLUMN_W - ox);
  h = MIN(h, mh - oy);
  if (w < 1 || h < 1 || ox < 0 || oy < 0) return;
  if (LockIsBlack()) {
    LockPaintNoGlass(cr, w, h);
    return;
  }
  if (!g->server || g->x != ox || g->y != oy || g->w != w || g->h != h ||
      g->mw != mw || g->mh != mh) {
    LockGlassFree(g);
    g->x = ox, g->y = oy, g->w = w, g->h = h, g->mw = mw, g->mh = mh;
    g->rows = mh / GLASS_CELL + 2;
    size_t nodes = (size_t)g->rows * GLASS_NODES * 3;
    size_t high = g->rows + 2 * GLASS_REACH;
    g->nodes = calloc(nodes, sizeof *g->nodes);
    g->fresh = calloc(nodes, sizeof *g->fresh);
    g->work = calloc(high * 3 * (2 * GLASS_NODES + 2 * GLASS_REACH), sizeof *g->work);
    g->image = cairo_image_surface_create(CAIRO_FORMAT_RGB24, w, h);
    g->server = cairo_surface_create_similar(cairo_get_target(cr),
                                             CAIRO_CONTENT_COLOR, w, h);
    if (!g->nodes || !g->fresh || !g->work ||
        cairo_surface_status(g->image) != CAIRO_STATUS_SUCCESS) {
      LockGlassFree(g);
      LockPaintNoGlass(cr, w, h);
      return;
    }
  }
  int known = frame >= 0 && g->frame == frame + 1;
  if (!known) LockGlassNodes(g, img);
  g->frame = frame + 1;
  const size_t row = GLASS_NODES * 3 * sizeof *g->nodes;
  int first = g->rows, last = -1;
  for (int j = 0; j < g->rows && !known; ++j) {
    if (memcmp((char *)g->nodes + j * row, (char *)g->fresh + j * row, row)) {
      if (first > j) first = j;
      last = j;
    }
  }
  if (last >= 0) {
    memcpy(g->nodes, g->fresh, g->rows * row);
    from = CLAMP((first - 1) * GLASS_CELL - oy, 0, h);
    to = CLAMP((last + 1) * GLASS_CELL - oy, 0, h);
  }
  if (to > from) {
    LockGlassRows(g, from, to);
    cairo_t *sc = cairo_create(g->server);
    cairo_set_source_surface(sc, g->image, 0, 0);
    cairo_rectangle(sc, 0, from, w, to - from);
    cairo_fill(sc);
    cairo_destroy(sc);
  }
  cairo_set_source_surface(cr, g->server, 0, 0);
  cairo_rectangle(cr, 0, 0, w, h);
  cairo_fill(cr);
}

#endif
