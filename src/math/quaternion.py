import math

from src.math.vector import Vector


class Quaternion:
    def __init__(self, w, x, y, z):
        self.w = w
        self.x = x
        self.y = y
        self.z = z

    def mult(self, other):
        if isinstance(other, (Quaternion, Vector)):
            w = self.w * other.w - self.x * other.x - self.y * other.y - self.z * other.z
            x = self.w * other.x + self.x * other.w + self.y * other.z - self.z * other.y
            y = self.w * other.y - self.x * other.z + self.y * other.w + self.z * other.x
            z = self.w * other.z + self.x * other.y - self.y * other.x + self.z * other.w

            return Quaternion(w, x, y, z)
        raise TypeError(f"cannot multiply Quaternion by {type(other).__name__}")

    def conjugate(self):
        return Quaternion(self.w, -self.x, -self.y, -self.z)

    def magnitude(self):
        return math.sqrt(self.w ** 2 + self.x ** 2 + self.y ** 2 + self.z ** 2)

    def normalize(self):
        magnitude = self.magnitude()
        self.w = self.w / magnitude
        self.x = self.x / magnitude
        self.y = self.y / magnitude
        self.z = self.z / magnitude

    def rotate_vector(self, vector: Vector):
        conjugated = self.conjugate()
        rotated = self.mult(vector).mult(conjugated).to_vector()
        return rotated

    def to_vector(self):
        return Vector(self.x, self.y, self.z)

    def __eq__(self, other):
        if isinstance(other, Quaternion):
            return (math.isclose(self.w, other.w, abs_tol=1e-9)
                    and math.isclose(self.x, other.x, abs_tol=1e-9)
                    and math.isclose(self.y, other.y, abs_tol=1e-9)
                    and math.isclose(self.z, other.z, abs_tol=1e-9))
        return False

    @classmethod
    def from_axis_angle(cls, axis: Vector, angle_rad):
        # axis must be normalized
        half_angle = angle_rad / 2
        sin_half = math.sin(half_angle)
        return cls(math.cos(half_angle), axis.x * sin_half, axis.y * sin_half, axis.z * sin_half)