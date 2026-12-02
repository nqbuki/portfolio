from game.projectiles import Projectile, update_projectiles
from game.world import Box

DT = 1.0 / 60.0


def test_projectile_flies_and_expires_at_range():
    p = Projectile("pistol", 0.0, 1.0, 0.0, 0.0, 0.0, 10.0, range=5.0)
    ps = [p]
    for _ in range(25):
        ps = update_projectiles(ps, DT)
    assert ps and p.z > 4.0
    for _ in range(10):
        ps = update_projectiles(ps, DT)
    assert ps == []


def test_projectile_stops_at_box_and_ground():
    box = Box(-1.0, 0.0, 2.0, 1.0, 2.0, 3.0)
    ps = [Projectile("spell", 0.0, 1.0, 0.0, 0.0, 0.0, 10.0, range=50.0)]
    for _ in range(30):
        ps = update_projectiles(ps, DT, [box])
    assert ps == []
    falling = [Projectile("pistol", 0.0, 0.1, 0.0, 0.0, -10.0, 0.0, range=50.0)]
    assert update_projectiles(falling, DT) == []
