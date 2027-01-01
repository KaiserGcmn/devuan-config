/* See LICENSE file for copyright and license details. */
#include <X11/XF86keysym.h>

/* appearance */
static const unsigned int borderpx  = 0;        /* no window borders */
static const unsigned int snap      = 32;       /* snap pixel */
static const int showbar            = 1;        /* 0 means no bar */
static int topbar                   = 0;        /* 0 means bottom bar; the settings window can change it, see tagcolors.h */
static const int barpadding         = 6;        /* bar height: font height plus this; the settings window can change it, the size of the font and symbolsize */
static const int statuspadding      = 6;        /* left and right of every panel */
static const int statusgap          = 3;        /* between two panels */
static int symbolsize               = 16;       /* height of the symbols in the panels; they were drawn for 16 */
static const int systrayspacing     = 2;        /* around the tray icons */
static const int pinwait            = 10;       /* seconds the place of the pinned icons stays free for them */
static const char *fonts[]          = { "Maple Mono:style=SemiBold:size=12" };
static const char dmenufont[]       = "Maple Mono:style=Medium:size=13";

/* soft black, dimmed whites, steel, and cobalt as the accent */
static const char col_bar[]         = "#101216";
static const char col_panel[]       = "#101318";
static const char col_line[]        = "#3A4045";  /* separators */
static const char col_bright[]      = "#DCDFE2";
static const char col_text[]        = "#D1D7DD";
static const char col_steel[]       = "#A9BBC5";
static const char col_accent[]      = "#6BAAEE";
static const char col_selected[]    = "#1D355A";  /* behind the selected tag */

static const char *colors[][3]      = {
	/*                        fg          bg            border   */
	[SchemeNorm]          = { col_steel,  col_bar,      "#262C36" },
	[SchemeSel]           = { "#E2E4E8",  col_selected, col_accent },
	[SchemeTitle]         = { col_text,   col_bar,      col_line },
	[SchemeTagSel]        = { col_bright, col_selected, col_accent },
	/* status panels */
	[SchemePanel]         = { col_text,   col_panel,    col_line },
	[SchemePanelDim]      = { col_steel,  col_panel,    col_line },    /* also the layout label */
	[SchemePanelBright]   = { col_bright, col_panel,    col_line },
	[SchemePanelAccent]   = { col_accent, col_panel,    col_accent },
	[SchemeGauge]         = { col_accent, "#161C28",    col_line },    /* bg: the empty part */
	[SchemeClockHour]     = { "#BCE2F8",  col_panel,    col_accent },
	/* battery symbol and gauge; idle on mains uses SchemeTagSel's fg */
	[SchemeBatCharge]     = { "#39FF14",  col_panel,    "#39FF14" },   /* charging */
	[SchemeBatUse]        = { "#1E9E3A",  col_panel,    "#1E9E3A" },   /* in use */
	[SchemeBatLow]        = { "#FF4050",  col_panel,    "#FF4050" },   /* 10 % or less, in use */
	/* CPU and RAM drift through these three colours with the load */
	[SchemeLoadLow]       = { "#E1E5E8",  col_panel,    "#E1E5E8" },
	[SchemeLoadMid]       = { "#FF8A1F",  col_panel,    "#FF8A1F" },
	[SchemeLoadHigh]      = { "#FF1A3C",  col_panel,    "#FF1A3C" },
	/* the badge of system-check */
	[SchemeAlert]         = { "#FF4050",  col_panel,    "#FF4050" },
};
/* percent where each of the three is reached, with smooth steps between them */
static const int loadlow            = 15;
static const int loadmid            = 50;
static const int loadhigh           = 85;

/* run once when dwm starts */
static const char autostart[]       = "/etc/dwm/autostart.sh";

/* tagging */
static const char *tags[] = { "1", "2", "3", "4", "5", "6", "7", "8", "9" };

static const Rule rules[] = {
	/* xprop(1):
	 *	WM_CLASS(STRING) = instance, class
	 *	WM_NAME(STRING) = title
	 */
	/* class      instance    title       tags mask     isfloating   monitor */
	{ "Gimp",     NULL,       NULL,       0,            1,           -1 },
};

/* layout(s) */
static const float mfact     = 0.55; /* factor of master area size [0.05..0.95] */
static const int nmaster     = 1;    /* number of clients in master area */
static const int resizehints = 1;    /* 1 means respect size hints in tiled resizals */
static const int lockfullscreen = 1; /* 1 will force focus on the fullscreen window */
static const int refreshrate = 120;  /* refresh rate (per second) for client move/resize */

static const Layout layouts[] = {
	/* symbol     arrange function */
	{ "TILE",     tile },    /* first entry is default */
	{ "FLOAT",    NULL },    /* no layout function means floating behavior */
	{ "MONO",     monocle }, /* shows "MONO N" with N windows */
};

/* key definitions */
#define MODKEY Mod1Mask
#define TAGKEYS(KEY,TAG) \
	{ MODKEY,                       KEY,      view,           {.ui = 1 << TAG} }, \
	{ MODKEY|ControlMask,           KEY,      toggleview,     {.ui = 1 << TAG} }, \
	{ MODKEY|ShiftMask,             KEY,      tag,            {.ui = 1 << TAG} }, \
	{ MODKEY|ControlMask|ShiftMask, KEY,      toggletag,      {.ui = 1 << TAG} },

/* helper for spawning shell commands in the pre dwm-5.0 fashion */
#define SHCMD(cmd) { .v = (const char*[]){ "/bin/sh", "-c", cmd, NULL } }

/* commands */
static char dmenumon[2] = "0"; /* component of dmenucmd, manipulated in spawn() */
static const char *dmenucmd[] = { "dmenu_run", "-m", dmenumon, "-fn", dmenufont, NULL };
static const char *termcmd[]  = { "urxvt", NULL };
/* opens a window for the clicked panel: "check", "cpu", "ram", "bat", "date" or "time", and the middle
 * of the panel on the screen; both are set by findpanel() at every click on the status text */
static char panelname[8], panelmiddle[12];
static const char *panelcmd[] = { "bar-panel", panelname, panelmiddle, NULL };
static const char *flameshotcmd[] = { "flameshot", "gui", NULL };

static const Key keys[] = {
	/* modifier                     key        function        argument */
	{ MODKEY,                       XK_p,      spawn,          {.v = dmenucmd } },
	{ MODKEY,                       XK_Return, spawn,          {.v = termcmd } },
	{ 0,                            XK_Print,  spawn,          {.v = flameshotcmd } },
	{ MODKEY|ControlMask,           XK_l,      spawn,          SHCMD("xset s activate") }, /* lock */
	{ MODKEY,                       XK_n,      spawn,          SHCMD("/usr/local/bin/dwm-dnd toggle") },
	/* volume and brightness keys (Fn+F1 to F6); plain F keys stay free */
	{ 0,              XF86XK_AudioRaiseVolume, spawn,          SHCMD("/usr/local/bin/dwm-volume up") },
	{ 0,              XF86XK_AudioLowerVolume, spawn,          SHCMD("/usr/local/bin/dwm-volume down") },
	{ 0,              XF86XK_AudioMute,        spawn,          SHCMD("/usr/local/bin/dwm-volume mute") },
	{ 0,              XF86XK_AudioMicMute,     spawn,          SHCMD("/usr/local/bin/dwm-volume mic-mute") },
	{ 0,              XF86XK_MonBrightnessDown, spawn,         SHCMD("/usr/local/bin/dwm-brightness down") },
	{ 0,              XF86XK_MonBrightnessUp,  spawn,          SHCMD("/usr/local/bin/dwm-brightness up") },
	{ MODKEY,                       XK_b,      togglebar,      {0} },
	{ MODKEY,                       XK_j,      focusstack,     {.i = +1 } },
	{ MODKEY,                       XK_k,      focusstack,     {.i = -1 } },
	{ MODKEY,                       XK_i,      incnmaster,     {.i = +1 } },
	{ MODKEY,                       XK_d,      incnmaster,     {.i = -1 } },
	{ MODKEY,                       XK_h,      setmfact,       {.f = -0.05} },
	{ MODKEY,                       XK_l,      setmfact,       {.f = +0.05} },
	{ MODKEY|ShiftMask,             XK_Return, zoom,           {0} },
	{ MODKEY,                       XK_Tab,    view,           {0} },
	{ MODKEY,                       XK_q,      killclient,     {0} },
	{ MODKEY,                       XK_t,      setlayout,      {.v = &layouts[0]} },
	{ MODKEY,                       XK_f,      setlayout,      {.v = &layouts[1]} },
	{ MODKEY,                       XK_m,      setlayout,      {.v = &layouts[2]} },
	{ MODKEY,                       XK_space,  setlayout,      {0} },
	{ MODKEY|ShiftMask,             XK_space,  togglefloating, {0} },
	{ MODKEY,                       XK_0,      view,           {.ui = ~0 } },
	{ MODKEY|ShiftMask,             XK_0,      tag,            {.ui = ~0 } },
	{ MODKEY,                       XK_comma,  focusmon,       {.i = -1 } },
	{ MODKEY,                       XK_period, focusmon,       {.i = +1 } },
	{ MODKEY|ShiftMask,             XK_comma,  tagmon,         {.i = -1 } },
	{ MODKEY|ShiftMask,             XK_period, tagmon,         {.i = +1 } },
	TAGKEYS(                        XK_1,                      0)
	TAGKEYS(                        XK_2,                      1)
	TAGKEYS(                        XK_3,                      2)
	TAGKEYS(                        XK_4,                      3)
	TAGKEYS(                        XK_5,                      4)
	TAGKEYS(                        XK_6,                      5)
	TAGKEYS(                        XK_7,                      6)
	TAGKEYS(                        XK_8,                      7)
	TAGKEYS(                        XK_9,                      8)
	{ MODKEY|ShiftMask,             XK_q,      quit,           {0} },
};

/* button definitions */
/* click can be ClkTagBar, ClkLtSymbol, ClkStatusText, ClkWinTitle, ClkClientWin, or ClkRootWin */
static const Button buttons[] = {
	/* click                event mask      button          function        argument */
	{ ClkLtSymbol,          0,              Button1,        setlayout,      {0} },
	{ ClkLtSymbol,          0,              Button3,        setlayout,      {.v = &layouts[2]} },
	{ ClkWinTitle,          0,              Button2,        zoom,           {0} },
	{ ClkStatusText,        0,              Button1,        spawn,          {.v = panelcmd } },
	{ ClkStatusText,        0,              Button2,        spawn,          {.v = termcmd } },
	/* mouse wheel on the title and the panels: volume */
	{ ClkStatusText,        0,              Button4,        spawn,          SHCMD("/usr/local/bin/dwm-volume wheel-up") },
	{ ClkStatusText,        0,              Button5,        spawn,          SHCMD("/usr/local/bin/dwm-volume wheel-down") },
	{ ClkWinTitle,          0,              Button4,        spawn,          SHCMD("/usr/local/bin/dwm-volume wheel-up") },
	{ ClkWinTitle,          0,              Button5,        spawn,          SHCMD("/usr/local/bin/dwm-volume wheel-down") },
	{ ClkClientWin,         MODKEY,         Button1,        movemouse,      {0} },
	{ ClkClientWin,         MODKEY,         Button2,        togglefloating, {0} },
	{ ClkClientWin,         MODKEY,         Button3,        resizemouse,    {0} },
	{ ClkTagBar,            0,              Button1,        view,           {0} },
	{ ClkTagBar,            0,              Button3,        toggleview,     {0} },
	{ ClkTagBar,            MODKEY,         Button1,        tag,            {0} },
	{ ClkTagBar,            MODKEY,         Button3,        toggletag,      {0} },
};
