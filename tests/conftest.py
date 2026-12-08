import os

from hypothesis import settings

# Local runs stay quick; CI digs deeper for counterexamples.
settings.register_profile("dev", max_examples=100)
settings.register_profile("ci", max_examples=500, deadline=None)
settings.load_profile(os.getenv("HYPOTHESIS_PROFILE", "dev"))
