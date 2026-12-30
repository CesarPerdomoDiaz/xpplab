"""Exercise physical acceptance with known errors, independent of either solver."""
import contextlib
import io
import unittest

import numpy as np

from check_corpus_observables import check_bucket_fill
from corpus_controls import bucket_observations


def samples(error=0.):
    # Synthetic trace with a hidden error in the last bucket, away from the endpoints.
    d = np.zeros((4001, 13))
    t = d[:, 0] = np.arange(4001, dtype=float) / 20
    d[:, 1:11] = (-.5 * np.expm1(-t / 10))[:, None]
    d[140, 10] += error
    return d


class BucketControl(unittest.TestCase):
    def test_all_samples_and_clocks_required(self):
        d = samples()
        self.assertLess(bucket_observations(d)["analytic_fill_error"], 1e-14)
        with self.assertRaises(ValueError):
            bucket_observations(d[:-1])
        with self.assertRaises(ValueError):
            bucket_observations(d[:, :-1])
        d[300, 0] = d[299, 0]
        with self.assertRaises(ValueError):
            bucket_observations(d)

    def test_current_input_can_fail_but_never_count_as_resolved(self):
        pair = dict(rows=[4001, 4001], columns=13, paired=4001, final_times=[200., 200.])
        wheel = {key: {"native_vs_wasm": pair, "native": bucket_observations(samples(error))}
                 for key, error in (("uniform-inflow", .00014), ("uniform-input", .000335),
                                    ("uniform-refined", .000041), ("uniform-fine", .0000041))}
        row = wheel["uniform-input"]["native"]
        self.assertEqual((row["fill_status"], row["peak_bucket"], row["peak_time"]),
                         ("outside_budget", 9, 7.))
        with contextlib.redirect_stdout(io.StringIO()):
            check_bucket_fill(wheel, "native")
            row["fill_status"] = "resolved"
            with self.assertRaisesRegex(AssertionError, "incorrect bucket decision"):
                check_bucket_fill(wheel, "native")
            row["fill_status"] = "outside_budget"
            for key, error in (("uniform-inflow", .000251), ("uniform-refined", .000251),
                               ("uniform-fine", .000026), ("uniform-fine", .00002)):
                bad = {**wheel, key: {**wheel[key], "native": bucket_observations(samples(error))}}
                with self.assertRaisesRegex(AssertionError, "bucket"):
                    check_bucket_fill(bad, "native")


if __name__ == "__main__":
    unittest.main()
