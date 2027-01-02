class ProxyIcon : Object {
    StatusNotifierItem item;
    Gtk.StatusIcon icon;
    DbusmenuGtk.Menu menu;
    string bus_name;
    bool closed = false;
    Cancellable cancellable = new Cancellable();
    ulong changed_handler;
    ulong icon_handler;
    Gdk.Event pending_menu_event;
    uint menu_timeout;

    public ProxyIcon(string name, string object) throws IOError {
        init.begin(name, object);
    }

    async void init(string name, string object) {
        bus_name = name;
        try {
            item = yield Bus.get_proxy(BusType.SESSION, name, object, DBusProxyFlags.DO_NOT_AUTO_START, cancellable);
        } catch (Error e) {
            // nothing to say if the item was removed meanwhile
            if (!closed && !(e is IOError.CANCELLED)) {
                message("SNI %s%s disappeared during setup: %s", name, object, e.message);
            }
            return;
        }
        if (closed) return;

        TrayWindow.hold();
        icon = new Gtk.StatusIcon();

        changed_handler = item.changed.connect(property => {
            switch(property) {
            case "tool-tip": set_tooltip(); break;
            }
        });
        icon_handler = item.icon_changed.connect(set_icon);

        // shown until the item's own icon can be loaded
        icon.set_from_icon_name("image-missing");
        set_icon();
        icon.set_title(item.title ?? item.id ?? "Application"); // MUST be called after an icon is set due to Gdk internals
        set_tooltip();

        icon.activate.connect(() => send_action.begin("Activate", new Variant("(ii)", 0, 0))); // TODO: consider smarter coordinate hints
        icon.button_press_event.connect(on_button_press);
        icon.scroll_event.connect(on_scroll);
    }

    bool on_button_press(Gdk.EventButton event) {
        if (event.button == 3) {
            string? path = item.menu;
            // made on the first click; "/" and "/NO_DBUSMENU" mean that there is none
            if (path != null && menu == null && path != "/" && path != "/NO_DBUSMENU") {
                menu = new DbusmenuGtk.Menu(bus_name, path);
                // the entries with a shortcut need a group, and it has to be there before they arrive
                menu.get_client().set_accel_group(new Gtk.AccelGroup());
            }
            if (menu != null) {
                // the entries arrive over D-Bus: wait for them, two seconds at most
                pending_menu_event = ((Gdk.Event) event).copy();
                if (menu_timeout != 0) Source.remove(menu_timeout);
                int64 deadline = get_monotonic_time() + 2000000;
                menu_timeout = Timeout.add(25, () => {
                    if (closed || get_monotonic_time() >= deadline) {
                        menu_timeout = 0;
                        pending_menu_event = null;
                        return Source.REMOVE;
                    }
                    if (menu != null && menu.get_client().get_root() != null && menu.get_children().length() > 0) {
                        menu_timeout = 0;
                        show_ready_menu();
                        return Source.REMOVE;
                    }
                    return Source.CONTINUE;
                });
                show_ready_menu();
                return true;
            }
            send_action.begin("ContextMenu", new Variant("(ii)", (int)event.x_root, (int)event.y_root));
            return true;
        }
        return false;
    }

    bool on_scroll(Gdk.EventScroll event) {
        switch(event.direction) {
            case Gdk.ScrollDirection.SMOOTH:
                 // It seems that we can safely ignore this
                 break;
            case Gdk.ScrollDirection.DOWN:
            case Gdk.ScrollDirection.UP:
                 send_action.begin("Scroll", new Variant("(is)", (int)event.delta_y, "vertical"));
                 break;
            case Gdk.ScrollDirection.LEFT:
            case Gdk.ScrollDirection.RIGHT:
                 send_action.begin("Scroll", new Variant("(is)", (int)event.delta_x, "horizontal"));
                 break;
            default: stderr.printf("unsupported scrolling event\n");
                 break;
        }
        return true;
    }

    void show_ready_menu() { // opens the menu of the pending right click, if it has entries
        if (closed || menu == null || pending_menu_event == null) return;
        if (menu.get_client().get_root() == null) return;
        if (menu.get_children().length() == 0) return;
        if (menu_timeout != 0) {
            Source.remove(menu_timeout);
            menu_timeout = 0;
        }
        show_shortcuts(menu.get_client().get_root());
        menu.popup_at_pointer(pending_menu_event);
        pending_menu_event = null;
    }

    // When a program changes the shortcut of an entry, the library goes on showing the old one, and
    // it shows "VoidSymbol" for a key that GTK does not know. So the labels get theirs from here.
    void show_shortcuts(Dbusmenu.Menuitem item) {
        unowned Gtk.MenuItem? entry = menu.get_client().menuitem_get(item);
        if (entry != null) {
            uint key;
            Gdk.ModifierType modifiers;
            DbusmenuGtk.menuitem_property_get_shortcut(item, out key, out modifiers);
            set_label_shortcut(entry, key == Gdk.Key.VoidSymbol ? 0 : key, modifiers);
        }
        foreach (unowned Dbusmenu.Menuitem child in item.get_children()) show_shortcuts(child);
    }

    void set_label_shortcut(Gtk.Widget widget, uint key, Gdk.ModifierType modifiers) {
        if (widget is Gtk.AccelLabel) {
            var label = (Gtk.AccelLabel) widget;
            label.set_accel_widget(null);
            label.set_accel(key, modifiers);
        } else if (widget is Gtk.Container) {
            ((Gtk.Container) widget).forall(child => set_label_shortcut(child, key, modifiers));
        }
    }

    async void send_action(string method, Variant args) { // does not block the other icons
        if (closed) return;
        var proxy = (DBusProxy) item;
        try {
            yield proxy.call(method, args, DBusCallFlags.NO_AUTO_START, 2000, cancellable);
        } catch (Error e) {
            if (!closed && proxy.get_name_owner() != null && !(e is IOError.CANCELLED)) {
                message("SNI %s: %s failed: %s", bus_name, method, e.message);
            }
        }
    }

    public void close() {
        closed = true;
        cancellable.cancel();
        if (item != null) {
            if (changed_handler != 0) SignalHandler.disconnect(item, changed_handler);
            if (icon_handler != 0) SignalHandler.disconnect(item, icon_handler);
            changed_handler = 0;
            icon_handler = 0;
        }
        if (icon != null) icon.set_visible(false);
        if (menu_timeout != 0) {
            Source.remove(menu_timeout);
            menu_timeout = 0;
        }
        pending_menu_event = null;
        if (menu != null) {
            // A call without an answer keeps the library's client alive for a second. It would tell the
            // freed menu that the program is gone, and look for the freed parents of the clicked entry.
            unowned DbusmenuGtk.Client client = menu.get_client();
            SignalHandler.disconnect_matched(client, SignalMatchType.DATA, 0, 0, null, null, menu);
            SignalHandler.disconnect_matched(client, SignalMatchType.ID, Signal.lookup("event-result", typeof(Dbusmenu.Client)), 0, null, null, null);
            menu.destroy();
            menu = null;
        }
    }

    void set_icon() {
        if (closed || icon == null) return;
        var name = item.icon_name;
        if (name != null && name != "") {
            /* Some apps wrongly set a filename for name, relying on this
             * undefined behavior. Since StatusIcon.set_from_file gives no
             * feedback, this check and race is about the best we can do. */
            if (name.contains("/") && FileUtils.test(name, FileTest.EXISTS)) {
                icon.set_from_file(name);
                return;
            }

            var theme = Gtk.IconTheme.get_for_screen(icon.screen);
            var path = item.icon_theme_path;
            if (path != null) {
                string[] paths;
                theme.get_search_path(out paths);
                if (!(path in paths)) {
                    theme.append_search_path(path);
                }
            }
            if (!theme.rescan_if_needed() && !theme.has_icon(name)) {
                /* Forcibly trigger a rescan in case the icon file was added
                 * after the theme has been scanned (new files don't change
                 * mtime if they're in a subdirectory). */
                string[] paths;
                theme.get_search_path(out paths);
                theme.set_search_path(paths);
            }

            set_icon_name(name);
            if (theme.has_icon(name)) {
                return;
            }
        }

        var pixmaps = item.icon_pixmap;
        if (pixmaps != null) {
            set_icon_pixmap(pixmaps);
        }
    }

    void set_icon_name(string name) {
        icon.set_from_icon_name(name);
    }

    void set_icon_pixmap(IconPixmap[] pixmaps) {
        if (pixmaps.length == 0) return;

        var pixmap = pixmaps[0]; // TODO: choose the best one

        // the size comes from the other program: check it before reading the data
        if (pixmap.width <= 0 || pixmap.height <= 0 || pixmap.width > 1024 || pixmap.height > 1024) return;
        if (pixmap.data.length != pixmap.width * pixmap.height * 4) return;

        // Convert from ARGB to RGBA, in a copy
        var data = new uint8[pixmap.data.length];
        for (int i = 0; i < data.length; i += 4) {
            data[i] = pixmap.data[i + 1];
            data[i + 1] = pixmap.data[i + 2];
            data[i + 2] = pixmap.data[i + 3];
            data[i + 3] = pixmap.data[i];
        }

        var pixbuf = new Gdk.Pixbuf.from_data(data, Gdk.Colorspace.RGB,
                true, 8, pixmap.width, pixmap.height, pixmap.width * 4);
        icon.set_from_pixbuf(pixbuf);
    }

    void set_tooltip() {
        if (closed || icon == null) return;
        var tooltip = item.tool_tip;
        string title = tooltip.title;
        string text = tooltip.text;

        if (text != null && text != "") {
            title += @"\n$(tooltip.text)";
        }
        icon.set_tooltip_markup(title);
    }
}
