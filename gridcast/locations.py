"""Weather locations. Weights are rough population shares and add up to 1."""

LOCATIONS: dict[str, tuple[float, float, float]] = {
    # name: (latitude, longitude, weight)
    "calgary": (51.05, -114.07, 0.40),
    "edmonton": (53.55, -113.49, 0.38),
    "red_deer": (52.27, -113.81, 0.05),
    "lethbridge": (49.70, -112.83, 0.05),
    "fort_mcmurray": (56.73, -111.38, 0.05),
    "grande_prairie": (55.17, -118.80, 0.04),
    "medicine_hat": (50.04, -110.68, 0.03),
}
