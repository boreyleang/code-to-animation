from math import sin, cos
from random import choice
from reel import *

class SantaNotFoundError(Exception): ...

cookies = 99
if cookies == 0:
    raise SantaNotFoundError("no cookies")

LIGHTS = ["red", "gold", "deepskyblue"]
for i in range(1300):
    h = 1 - (1 - i / 1300) ** 0.6
    r = (1 - h) * (0.5 - h * 5 % 1 * 0.2)
    x = r * cos(i * 2.4)
    z = r * sin(i * 2.4)
    if i % 6:
        char(x, h, z, "limegreen")
    else:
        light(x, h, z, choice(LIGHTS))
star(0, 1.04)
snow(160)
spin(0.7)
say("Merry Christmas,", "my friends!")
