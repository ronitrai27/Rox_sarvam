#!/bin/bash
# Starts the screen, a browser, the hands and the door for the live view. E2B keeps a picture of all of it running, so a new computer is ready at once.
export DISPLAY=:0
Xvfb :0 -ac -screen 0 1280x800x24 -nolisten tcp &
until xdotool getmouselocation >/dev/null 2>&1; do sleep 0.2; done
xfwm4 --compositor=off &
google-chrome --remote-debugging-port=9222 --user-data-dir=/home/user/rox --no-first-run --no-default-browser-check \
  --password-store=basic --disable-features=Translate --window-position=0,0 --window-size=1280,800 --start-maximized about:blank &
(cd /opt/noVNC/utils/websockify && exec python3 -m websockify --web /opt/noVNC 6080 localhost:5900) &
exec python3 /home/user/hands.py
