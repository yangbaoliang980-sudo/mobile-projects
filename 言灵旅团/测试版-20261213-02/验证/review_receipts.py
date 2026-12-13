"""Temporary review fixtures. No user library, network or UI."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
import unittest

sys.path.insert(0, str(Path(sys.argv.pop(1)).resolve(strict=True)))
from study_review_desk import dispatch, KEY


class Desk(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = {}
        self.writes = 0
        self.checks = 0
        self.card = dict(id=55, note_id=60, token='example', summary='手')
        self.proof = self.root/'review-desk'/'local.json'
        self.want = [1797024000111, 55, 3]
        self.response = self.want
        self.recover = self.want
        self.opened = self.send('open')
        self.send('flip')

    def send(self, action, rating=3):
        def native(op, **args):
            if op == 'info':
                return {'scope':'example'}
            if op == 'pool':
                return {'cards':[] if 55 in args['excluded_cards'] else [self.card]}
            if op == 'back':
                return {'back_display':'て'}
            if op == 'rate':
                self.writes += 1
                self.proof = Path(args['proof'])
                self.proof.with_suffix('.intent').write_text(json.dumps(self.want))
                self.proof.write_text(json.dumps(dict(review=self.response)))
                return {}
            if op == 'check':
                self.checks += 1
                self.proof.write_text(json.dumps(dict(review=self.recover)))
                return {}
            raise AssertionError(op)
        body = dict(action=action, rating=rating)
        if action != 'open':
            body.update(id=self.opened['id'],request=self.opened['request'])
        return dispatch(body, self.root, lambda k:deepcopy(self.db.get(k)),
                        lambda k,v:self.db.update({k:deepcopy(v)}), native, {}, {'demo':True}, None)

    def test_valid_duplicate_and_exhaustion(self):
        self.assertEqual(self.send('rate')['reviewed'], 1)
        self.assertIsNone(self.send('rate')['card'])
        with self.assertRaises(ValueError):
            self.send('rate', 1)
        self.assertEqual((self.writes,self.checks), (1,0))

    def test_wrong_card(self):
        self.response = [self.want[0],56,3]
        self.send('rate')
        self.assertEqual(self.db[KEY]['log'][0]['review']['review'], self.want)
        self.assertEqual((self.writes,self.checks), (1,1))

    def test_wrong_rating(self):
        self.response = self.recover = [self.want[0],55,1]
        with self.assertRaisesRegex(ValueError,'凭据'):
            self.send('rate')
        self.assertEqual(self.db[KEY]['log'], [])
        self.assertIsNotNone(self.db[KEY]['pending'])
        self.recover = self.want
        self.assertEqual(self.send('open')['reviewed'], 1)
        self.assertEqual(self.writes, 1)

    def test_invalid_types(self):
        self.response = self.recover = [True,55,3]
        with self.assertRaisesRegex(ValueError, '凭据'):
            self.send('rate')
        self.assertEqual(self.db[KEY]['log'], [])

    def test_broken_json_after_interruption(self):
        self.response = self.recover = None
        with self.assertRaisesRegex(ValueError, '凭据'):
            self.send('rate')
        self.proof.write_text('{')
        self.recover = self.want
        self.assertEqual(self.send('refresh')['reviewed'], 1)
        self.assertEqual(self.writes, 1)

    def test_no_intent_no_retry(self):
        self.response = self.recover = []
        with self.assertRaisesRegex(ValueError,'凭据'):
            self.send('rate')
        self.proof.with_suffix('.intent').unlink()
        with self.assertRaisesRegex(ValueError,'凭据'):
            self.send('stop')
        self.assertEqual((self.writes,self.checks), (1,1))
        self.assertFalse(self.db[KEY]['ended'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
