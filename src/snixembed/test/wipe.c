#define _GNU_SOURCE
#include <dlfcn.h>
#include <malloc.h>
#include <string.h>
/* what is freed is emptied at once, so that using it afterwards shows */
void free(void *p) { static void (*real)(void *); if (!real) real = dlsym(RTLD_NEXT, "free"); if (p) memset(p, 0, malloc_usable_size(p)); real(p); }
