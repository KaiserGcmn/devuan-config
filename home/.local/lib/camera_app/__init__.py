"""The window of the `camera` command (2026-12-23).

early.py     starts the camera before the window is there
modes.py     which pictures the camera offers, and the best of them
window.py    the window and its modes
preview.py   the moving picture of the camera; direct.py lets the graphics chip draw it
clean.py     one photo without grain out of several pictures
gallery.py   what was taken: look, play, copy, delete
recorder.py  one video
codes.py     QR codes, also in picture files
zoom.py      which part of the picture is used
wifi.py      joins the network of a QR code
share.py     shows the network in use as a QR code
document.py  a photo of a page becomes a page of a PDF
page.py      the corners of a page, before it is added
wlan.py      the Wi-Fi of this computer, for wifi.py and share.py
controls.py  the settings inside the camera, such as the brightness
look.py      colours and buttons
check.py     what is missing on this computer
base.py      small helpers

Its home is https://github.com/KaiserGcmn/camera-app, where the tests are too.
"""
import gi

for _name, _version in (('Gst', '1.0'), ('Gdk', '3.0'), ('Gtk', '3.0')):
    gi.require_version(_name, _version)
