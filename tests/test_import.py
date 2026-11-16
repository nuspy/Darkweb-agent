import darkweb
from darkweb.navigation import ENGINES


def test_the_package_names_its_two_navigation_engines():
    assert darkweb.__version__ and ENGINES == ("own", "agent-browser")
