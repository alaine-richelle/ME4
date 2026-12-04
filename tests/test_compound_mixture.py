import unittest

from benchmarks.compound_mixture import mix, score


def row(identifier):
    return {'id': str(identifier), 'file': f'{identifier}.txt'}


class CompoundMixtureTests(unittest.TestCase):
    def test_baseline_and_deduplicated_mixture(self):
        base = [row(i) for i in range(1, 9)]
        clauses = [[row(1), row(9)], [row(10), row(11)]]
        self.assertEqual(mix(base, clauses, 8), base)
        mixed = mix(base, clauses, 6)
        self.assertEqual([r['id'] for r in mixed], ['1', '2', '3', '4', '5', '6', '10', '9'])

    def test_page_scores(self):
        ndcg, recall = score([row(1), row(2)], {'1': 2, '2': 1})
        self.assertEqual(ndcg, 1)
        self.assertEqual(recall, 1)


if __name__ == '__main__':
    unittest.main()
