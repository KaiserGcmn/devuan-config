// GTK looks up the window of the tray when a tray icon begins to watch it, and again when the icon goes. It does not know
// the window the first time, but the second time it does, because an icon was put into it meanwhile. So it looks in
// the wrong place for what it has to take away, and goes on calling the freed icon with every X event. That ends in
// a crash as soon as the memory is used for something else (2027-01-02, test/t_gone.py).
// Here the window is made known before any icon asks, and stays so.
namespace TrayWindow {
    Gdk.Window? window;

    // Before the first icon: what was added first is called first.
    void start() {
        Gdk.get_default_root_window().add_filter(on_root_event);
        hold();
    }

    void hold() {
        var display = (Gdk.X11.Display) Gdk.Display.get_default();
        var screen = (Gdk.X11.Screen) Gdk.Screen.get_default();
        var selection = Gdk.X11.get_xatom_by_name_for_display(display, "_NET_SYSTEM_TRAY_S%d".printf(screen.get_screen_number()));
        X.Window owner = display.get_xdisplay().get_selection_owner(selection);
        if (owner == X.None) return;
        window = new Gdk.X11.Window.foreign_for_display(display, owner); // the same one again if it is known
        if (window != null) window.set_events(Gdk.EventMask.STRUCTURE_MASK | Gdk.EventMask.PROPERTY_CHANGE_MASK); // as GTK does; its end is noticed
    }

    // A new tray tells it to the root window, and the icons ask for its window then.
    Gdk.FilterReturn on_root_event(Gdk.XEvent event, Gdk.Event unused) {
        if (((X.Event*) event)->type == X.EventType.ClientMessage) hold();
        return Gdk.FilterReturn.CONTINUE;
    }
}
