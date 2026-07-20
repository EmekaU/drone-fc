import math


class Vector:
    def __init__(self, x, y, z):
        self.w = 0
        self.x = x
        self.y = y
        self.z = z

    def magnitude(self):
        return math.sqrt(self.x ** 2 + self.y ** 2 + self.z ** 2)

    def normalize(self):
        magnitude = self.magnitude()
        self.x = self.x / magnitude
        self.y = self.y / magnitude
        self.z = self.z / magnitude

    def __eq__(self, other):
        if isinstance(other, Vector):
            return (math.isclose(self.x, other.x, abs_tol=1e-9)
                    and math.isclose(self.y, other.y, abs_tol=1e-9)
                    and math.isclose(self.z, other.z, abs_tol=1e-9))
        return False