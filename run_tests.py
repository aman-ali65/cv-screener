import sys
import unittest

if __name__ == "__main__":
    suite1 = unittest.defaultTestLoader.loadTestsFromName("test_analyzer")
    suite2 = unittest.defaultTestLoader.loadTestsFromName("tests.test_heuristics")
    all_tests = unittest.TestSuite([suite1, suite2])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(all_tests)
    with open("test_output.txt", "w") as f:
        f.write(f"Ran: {result.testsRun}, Errors: {len(result.errors)}, Failures: {len(result.failures)}\n")
    sys.exit(0 if result.wasSuccessful() else 1)
