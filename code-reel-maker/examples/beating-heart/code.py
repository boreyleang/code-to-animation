from math import exp
from random import uniform
from reel import *

def in_heart(x, y):
    a = x * x + y * y - 1
    return a ** 3 < x * x * y ** 3

def frame(t):
    b = 0.36 + 0.05 * exp(-4 * (t % 0.8))
    for i in range(1500):
        x = uniform(-1.2, 1.2)
        y = uniform(-1.1, 1.3)
        z = uniform(-0.1, 0.1)
        if in_heart(x, y):
            x, y = x * b, 0.5 + y * b
            char(x, y, z, "hotpink")

sky("#3a0d2e")
say("Code with love")
