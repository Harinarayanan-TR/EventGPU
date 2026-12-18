"""Open the upgraded dashboard once when an older monitor is already running."""
from pathlib import Path
import sys

from premiere import published

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / 'renders/singularity/queue/four'


def open_terminal(folder, visible=True):
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    gi.require_version('Vte', '2.91')
    from gi.repository import Gdk, GLib, Gtk, Pango, Vte

    window = Gtk.Window(title="The Last Light  /  Director's Cut")
    term = Vte.Terminal()
    term.set_font(Pango.FontDescription('DejaVu Sans Mono 12'))
    bg = Gdk.RGBA()
    bg.parse('#040610')
    term.set_color_background(bg)
    term.set_scrollback_lines(0)
    window.add(term)
    window.set_position(Gtk.WindowPosition.CENTER)
    window.set_default_size(94 * term.get_char_width() + 4, 26 * term.get_char_height() + 4)
    window.connect('destroy', lambda *_: Gtk.main_quit())
    term.connect('child-exited', lambda *_: window.destroy())
    term.show()
    if visible:
        window.show_all()
    else:
        window.realize()
        term.realize()
    args = [sys.executable, '-B', str(ROOT / 'singularity/dashboard.py'), str(folder), '--watch']
    def spawned(widget, pid, error, data):
        if error:
            print(error, file=sys.stderr)
            window.destroy()
    term.spawn_async(Vte.PtyFlags.DEFAULT, str(ROOT), args, None, GLib.SpawnFlags.DEFAULT,
                     None, None, -1, None, spawned, None)
    return window, term


if __name__ == '__main__':
    if not published(QUEUE):
        sys.exit('No published 4K master.')
    window, terminal = open_terminal(QUEUE)
    from gi.repository import Gtk
    Gtk.main()
