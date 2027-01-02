"""A camera that has neither JPEG nor full HD: small pictures, 15 a second, 4:3."""
from desk import *

desk = Desk(242)
try:
    p = desk.camera(PICTURE='small')
    desk.key('space')
    time.sleep(0.7)
    photo = Image.open(desk.files('.jpg')[0]).convert('RGB')
    edges = [photo.getpixel((x, 300)) for x in (100, 1820)]
    desk.check('a photo in the usual size, with a black edge at both sides', photo.size == (1920, 1080) and max(map(max, edges)) <= 16, (photo.size, edges))
    colours = [photo.getpixel((x, 300)) for x in (350, 960, 1600)]
    desk.check('the colours are right', abs(colours[0][0] - 255) < 8 and abs(colours[0][2] - 255) < 8 and colours[1][1] > 150 and colours[1][0] < 30 and
               colours[2][2] > 150 and colours[2][1] < 30, colours)
    desk.key('v', 'space')
    desk.wait(lambda q: 'Recording 00:03' in q['texts'], 9)        # a busy computer needs longer to begin
    desk.key('space')
    time.sleep(1.4)
    film = desk.files('.mp4')
    about = desk.do('/usr/bin/ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries', 'stream=width,height,avg_frame_rate', '-of', 'csv=p=0', film[0]).stdout.strip() if film else ''
    desk.check('a video, 30 a second', about.startswith('1920,1080,') and 25 < eval(about.split(',')[2]) < 33, about)
    desk.end(p)
finally:
    desk.close()
