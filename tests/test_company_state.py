"""company_info keeps the SEC's business-address state, for the agents map (made-up submissions, no internet)."""
import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sec_crawler
from tests.test_amendments import SUBMISSIONS


class Reply:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def info_for(addresses):
    data = copy.deepcopy(SUBMISSIONS)
    if addresses is not None:
        data["addresses"] = addresses
    with mock.patch.object(sec_crawler, "get", return_value=Reply(data)):
        return sec_crawler.company_info("AAA", "0000000001")[0]


class StateTest(unittest.TestCase):
    def test_us_state_from_the_business_address(self):
        info = info_for({"business": {"city": "CUPERTINO", "stateOrCountry": "CA"}, "mailing": {"stateOrCountry": "NV"}})
        self.assertEqual((info["state"], info["city"]), ("CA", "CUPERTINO"))

    def test_a_foreign_code_is_kept_but_not_a_state(self):
        info = info_for({"business": {"city": "DUBLIN", "stateOrCountry": "L2"}})
        self.assertIsNone(info["state"])
        self.assertEqual(info["country_code"], "L2")

    def test_no_address_means_no_state(self):
        self.assertIsNone(info_for(None)["state"])


if __name__ == "__main__":
    unittest.main()
