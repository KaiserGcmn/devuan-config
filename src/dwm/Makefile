# dwm, built for this desktop. See README.md.

VERSION = 6.8
LIBS    = -lX11 -lXinerama -lfontconfig -lXft -lcairo -lm
CFLAGS  = -std=c99 -pedantic -Wall -Wextra -Wno-deprecated-declarations \
          -Wno-sign-compare -Wno-unused-parameter -Os -I/usr/include/freetype2 \
          -D_DEFAULT_SOURCE -D_XOPEN_SOURCE=700 -DVERSION=\"${VERSION}\" -DXINERAMA
OBJ     = drw.o dwm.o util.o

dwm: ${OBJ}
	${CC} -o $@ ${OBJ} ${LIBS}

${OBJ}: appearance_colors.h config.h drw.h neon.h panels.h pertag.h recover.h systray.h tagcolors.h util.h Makefile

clean:
	rm -f dwm ${OBJ}

.PHONY: clean
