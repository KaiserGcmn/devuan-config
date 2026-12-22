/* See LICENSE file for copyright and license details. */
/* Default settings; can be overriden by command line. dwm passes the font of dmenucmd in
 * its config.h. Colours and corners can be replaced at run time (appearance_colors.h). */

/* sizes in pixels; the panels on the bar use the same corners and paddings */
static const int width      = 600;
static const int inputh     = 48;    /* the line where you type */
static const int rowh       = 32;
static const int listpad    = 8;     /* around the list */
static const int textpad    = 12;    /* before and after the text of a row */
static int radius           = 10;    /* corners of the window */
static int rowradius        = 8;     /* corners of the selected row */

/* -fn option overrides fonts[0]; default X11 font or font set */
static const char *fonts[] = { "Maple Mono:style=Medium:size=13" };
static const char *prompt      = NULL;      /* -p  option; prompt to the left of input field */
static const char placeholder[] = "Run a program";     /* while nothing is typed */
static const char *colors[SchemeLast][2] = {
	/*                  fg         bg       */
	[SchemeNorm]    = { "#DCDFE3", "#0F1216" },
	[SchemeSel]     = { "#E2E4E8", "#284672" },
	[SchemeOut]     = { "#6BAAEE", "#0F1216" },  /* chosen with Ctrl+Return; fg: also the text cursor */
	[SchemeDim]     = { "#5E6A73", "#0F1216" },  /* placeholder, prompt and count */
	[SchemeFrame]   = { "#3A4045", "#1A1E22" },  /* the frame; bg: the line below the input */
};
/* -l option; number of lines in the list */
static int lines      = 12;

/*
 * Characters not considered part of a word while deleting words
 * for example: " /?\"&[]"
 */
static const char worddelimiters[] = " ";
