"""Tablet coordinates to screen pixels, and four-point calibration."""


def project(x, y, screen, origin, device):
    left, top, width, height = screen[:4]
    return (
        left + round(x * (width - 1) / device.max_x) - origin[0],
        top + round(y * (height - 1) / device.max_y) - origin[1],
    )


def fit(samples):
    # Four corners in clockwise order, starting at the top left.
    src, dst = zip(*samples)

    def basis(points):
        a, b, c, d = points
        return [
            (sum(v) / 4, (-v[0] + v[1] + v[2] - v[3]) / 4, (-v[0] - v[1] + v[2] + v[3]) / 4)
            for v in zip(a, b, c, d)
        ]

    (x, a, b), (y, c, d) = basis(src)
    det = a * d - b * c
    if abs(det) < 10000:
        raise ValueError
    coeff = []
    for center, u, v in basis(dst):
        m, n = (u * d - v * c) / det, (v * a - u * b) / det
        coeff.append((m, n, center - m * x - n * y))
    if any(
        abs(actual - target) > 25
        for point, goal in samples
        for actual, target in zip(adjust(point, coeff), goal)
    ):
        raise ValueError
    return coeff


def adjust(point, coeff):
    x, y = point
    return tuple(round(m * x + n * y + t) for m, n, t in coeff) if coeff else point
