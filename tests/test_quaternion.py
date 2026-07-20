import math

from src.math.quaternion import Quaternion
from src.math.vector import Vector

X_AXIS = Vector(1, 0, 0)
Y_AXIS = Vector(0, 1, 0)
Z_AXIS = Vector(0, 0, 1)


def test_1_quarter_turn():
    """Rotating (1,0,0) by 90 degrees about Z gives (0,1,0) - the sandwich works."""
    q = Quaternion.from_axis_angle(Z_AXIS, math.radians(90))
    result = q.rotate_vector(Vector(1, 0, 0))
    assert result == Vector(0, 1, 0), f"got ({result.x}, {result.y}, {result.z})"


def test_2_repeatable():
    """A second 90-degree turn carries (0,1,0) on to (-1,0,0)."""
    q = Quaternion.from_axis_angle(Z_AXIS, math.radians(90))
    once = q.rotate_vector(Vector(1, 0, 0))
    twice = q.rotate_vector(once)
    assert twice == Vector(-1, 0, 0), f"got ({twice.x}, {twice.y}, {twice.z})"


def test_3_multiplication_composes():
    """Two 45-degree turns composed with mult equal one 90-degree turn."""
    half = Quaternion.from_axis_angle(Z_AXIS, math.radians(45))
    combined = half.mult(half)
    result = combined.rotate_vector(Vector(1, 0, 0))
    assert result == Vector(0, 1, 0), f"got ({result.x}, {result.y}, {result.z})"


def test_4_order_matters():
    """90 about X then 90 about Y lands somewhere different than Y then X."""
    qx = Quaternion.from_axis_angle(X_AXIS, math.radians(90))
    qy = Quaternion.from_axis_angle(Y_AXIS, math.radians(90))
    x_then_y = qy.mult(qx)
    y_then_x = qx.mult(qy)
    v = Vector(1, 0, 0)
    a = x_then_y.rotate_vector(v)
    b = y_then_x.rotate_vector(v)
    assert a != b, "rotation order made no difference - it must"


def test_5_identity_does_nothing():
    """The identity quaternion (1,0,0,0) leaves any vector untouched."""
    identity = Quaternion(1, 0, 0, 0)
    v = Vector(3, -2, 5)
    result = identity.rotate_vector(v)
    assert result == v, f"got ({result.x}, {result.y}, {result.z})"


def test_6_product_stays_unit_length():
    """The product of two unit quaternions is a unit quaternion - no silent scaling."""
    q1 = Quaternion.from_axis_angle(X_AXIS, math.radians(37))
    q2 = Quaternion.from_axis_angle(Z_AXIS, math.radians(118))
    product = q1.mult(q2)
    assert math.isclose(product.magnitude(), 1.0, abs_tol=1e-9), \
        f"magnitude drifted to {product.magnitude()}"


def test_7_axis_does_not_move():
    """The axis of a rotation is the line that does not move - even a tilted one."""
    axis = Vector(1, 1, 0)
    axis.normalize()
    q = Quaternion.from_axis_angle(axis, math.radians(123))
    result = q.rotate_vector(axis)
    assert result == axis, f"axis moved to ({result.x}, {result.y}, {result.z})"


def test_8_sandwich_does_not_leak():
    """The sandwich result is a pure quaternion: w stays 0. The conjugate repairs the leak."""
    axis = Vector(2, -1, 3)
    axis.normalize()
    q = Quaternion.from_axis_angle(axis, math.radians(77))
    raw = q.mult(Vector(0.3, -1.2, 2.0)).mult(q.conjugate())
    assert math.isclose(raw.w, 0.0, abs_tol=1e-9), f"leaked w = {raw.w}"


TESTS = [
    test_1_quarter_turn,
    test_2_repeatable,
    test_3_multiplication_composes,
    test_4_order_matters,
    test_5_identity_does_nothing,
    test_6_product_stays_unit_length,
    test_7_axis_does_not_move,
    test_8_sandwich_does_not_leak,
]


def main():
    failures = 0
    for test in TESTS:
        try:
            test()
            print(f"PASS  {test.__name__}")
        except AssertionError as e:
            failures += 1
            print(f"FAIL  {test.__name__}: {e}")
    print(f"\n{len(TESTS) - failures}/{len(TESTS)} passed")
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
