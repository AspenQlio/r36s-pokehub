"""What PokeHub.sh runs. Python compiles the script it is given at every start, but keeps the compiled form of
what that script imports (__pycache__): pokehub.py is imported from here, so the R36S compiles it only once."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pokehub  # noqa: E402

sys.exit(pokehub.main())
