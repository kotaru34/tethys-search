# Offline tests for the warm session pool. No browser, no network, no provider traffic.
import tempfile
import unittest

from tethys_search.fetch_policy import FetchError
from pathlib import Path
from pathlib import Path
from tethys_search.fetch_session import (SessionPool, WarmSession, load_cookies, load_stable_identity,
                                         release_lock, save_cookies, session_dir, STALE_CLAIM_SECONDS)


class FakeSession:
    def __init__(self, identity, session_id=None):
        self.identity = identity
        self.session_id = session_id
        self.cookies_value = []
        self.closed = False

    def cookies(self):
        return self.cookies_value

    def close(self):
        self.closed = True


class FakeBackend:
    def __init__(self, draw):
        self.draw = draw
        self.opened = []
        self.last_storage = None

    def open(self, profile, identity, storage_state=None, session_id=None):
        self.last_storage = storage_state
        self.session_id = session_id
        session = FakeSession(identity, session_id)
        self.opened.append((profile, session))
        return session


class SessionPoolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.now = [1000.0]
        self.clock = lambda: self.now[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_identity_is_drawn_once_and_reused(self):
        calls = []

        def draw(profile):
            calls.append(profile)
            return {'ua': 'stable', 'profile': profile}

        backend = FakeBackend(draw)
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        self.now[0] += 60
        second = pool.get()
        self.assertIs(first['handle'], second['handle'])
        self.assertEqual(len(backend.opened), 1)
        self.assertEqual(calls, ['standard'])
        self.assertEqual(second['uses'], 2)
        # The same stable identity is read back by a later process.
        self.assertEqual(load_stable_identity(self.root, 'standard'), first['identity'])

    def test_sessions_are_never_shared_across_profiles(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        standard = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        private = SessionPool(self.root, backend, profile='private', clock=self.clock)
        first = standard.get()
        second = private.get()
        self.assertIsNot(first['handle'], second['handle'])
        self.assertEqual(len(backend.opened), 2)
        self.assertEqual(standard.stats()[0]['profile'], 'standard')
        self.assertEqual(private.stats()[0]['profile'], 'private')

    def test_one_warm_session_per_profile_across_pool_instances(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        holder = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = holder.get()
        other = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        with self.assertRaises(FetchError):
            other.get()
        # The second holder did not open anything while the slot was claimed.
        self.assertEqual(len(backend.opened), 1)
        holder.close()
        row = other.get()
        self.assertEqual(len(backend.opened), 2)
        # The next holder inherits the stable identity but not the previous session record.
        self.assertEqual(row['identity'], first['identity'])
        self.assertNotEqual(row['session_id'], first['session_id'])

    def test_idle_ceiling_closes_and_reopens_inside_the_pool(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        self.now[0] += 901
        second = pool.get()
        self.assertIsNot(first['handle'], second['handle'])
        self.assertTrue(first['handle'].closed)
        self.assertEqual(len(backend.opened), 2)
        self.assertEqual(second['identity'], first['identity'])

    def test_reuse_ceiling_forces_a_new_session(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        for _ in range(39):
            pool.get()
        third = pool.get()
        self.assertTrue(first['handle'].closed)
        self.assertEqual(len(backend.opened), 2)

    def test_quarantine_is_observed_instead_of_bypassed(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        with self.assertRaises(FetchError):
            pool.get(quarantine=lambda profile, scope: True)
        # No new session opens while the window stands, and the held session is not disturbed.
        self.assertEqual(len(backend.opened), 1)
        self.assertFalse(first['handle'].closed)
        reopened = pool.get(quarantine=lambda profile, scope: False)
        self.assertIs(reopened['handle'], first['handle'])

    def test_cookies_persist_per_profile_only(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        standard = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        entry = standard.get()
        entry['handle'].cookies_value = [{'name': 'SG_SS', 'domain': 'google.com', 'value': 'x'},
                                        {'bad': 'not a cookie'}]
        self.assertEqual(standard.commit_cookies(), 1)
        self.assertEqual(len(load_cookies(self.root, 'standard')), 1)
        self.assertEqual(load_cookies(self.root, 'private'), [])
        standard.close()
        restored = FakeBackend(lambda profile: {'profile': profile})
        second = SessionPool(self.root, restored, profile='standard', clock=self.clock)
        row = second.get()
        self.assertEqual(row['restored_cookies'], 1)
        # The storage state handed to a new session is the persisted store.
        self.assertEqual(restored.last_storage, [{'name': 'SG_SS', 'domain': 'google.com', 'value': 'x'}])

    def test_ledger_attributes_a_result_to_the_session_not_the_process(self):
        from tethys_quality import ledger
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        entry = pool.get()
        state = {}
        ledger.record(state, profile='standard', scope='fetch', target_name=entry['session_id'],
                     path='browser', outcome='ok', elapsed_ms=100)
        row = ledger.summary(state)[0]
        self.assertEqual(row['target'], pool.session_id)
        self.assertEqual(row['by_path'], {'browser': 1})

    def test_warm_session_does_not_read_cookies_after_close(self):
        session = WarmSession(None, None, {'profile': 'standard'}, 's1')
        self.assertFalse(session.closed)
        self.assertTrue(session.close())
        self.assertEqual(session.cookies(), [])
        self.assertFalse(session.close())

    def test_scope_rejects_unknown_profile_and_bad_input(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        with self.assertRaises(FetchError):
            SessionPool(self.root, backend, profile='standardx', clock=self.clock).get()
        with self.assertRaises(FetchError):
            save_cookies(self.root, 'standard', 'not a list')
        with self.assertRaises(FetchError):
            load_stable_identity(self.root, 'standard', None)


    def test_failed_launch_releases_the_profile_slot(self):
        class FailingBackend(FakeBackend):
            def open(self, profile, identity, storage_state=None, session_id=None):
                raise RuntimeError('browser not installed')
        backend = FailingBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        with self.assertRaises(RuntimeError):
            pool.get()
        # The slot is free for the next holder, so a failed launch does not strand the profile.
        other = SessionPool(self.root, FakeBackend(lambda profile: {'profile': profile}), profile='standard', clock=self.clock)
        row = other.get()
        self.assertEqual(len(other._open), 1)

if __name__ == '__main__':
    unittest.main()


class StaleClaimTests(unittest.TestCase):
    """Recovery for a claim left by a run that no longer exists. Offline: no browser, no clock
    drift except what the test controls."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.now = [1000.0]
        self.clock = lambda: self.now[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_fresh_claim_still_blocks_even_for_another_owner(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        holder = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        holder.get()
        other = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        with self.assertRaises(FetchError):
            other.get()
        self.assertEqual(len(backend.opened), 1)

    def test_a_claim_past_the_ceiling_is_cleared_and_the_slot_is_taken(self):
        # A live session cannot outlive MAX_AGE_SECONDS, so a claim older than that plus the
        # margin cannot belong to a running session.
        backend = FakeBackend(lambda profile: {'profile': profile})
        dead = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        dead.get()
        self.now[0] += STALE_CLAIM_SECONDS + 1
        recovered = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        row = recovered.get()
        self.assertEqual(len(backend.opened), 2)
        # Recovery takes a new session record; it does not inherit the stranded one.
        self.assertNotEqual(row['session_id'], dead.session_id)

    def test_inside_the_ceiling_nothing_is_stolen(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        holder = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        holder.get()
        self.now[0] += STALE_CLAIM_SECONDS - 1
        other = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        with self.assertRaises(FetchError):
            other.get()
        self.assertEqual(len(backend.opened), 1)

    def test_a_claim_with_no_readable_age_is_not_guessed_at(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        # A stale claim is found in a profile directory that already exists.
        path = session_dir(self.root, 'standard') / 'session.lock'
        path.write_text('999999', encoding='utf-8')  # owner only, no age recorded
        self.now[0] += STALE_CLAIM_SECONDS + 10
        with self.assertRaises(FetchError):
            pool.get()
        self.assertEqual(len(backend.opened), 0)

    def test_a_claim_taken_over_is_not_released_by_the_old_owner(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        dead = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        dead.get()
        self.now[0] += STALE_CLAIM_SECONDS + 1
        recovered = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        recovered.get()
        # The stranded run cannot clear the new claim when it is finally closed.
        self.assertFalse(release_lock(self.root, 'standard', id(dead)))
        self.assertTrue(release_lock(self.root, 'standard', id(recovered)))

    def test_the_reclaimer_that_loses_is_refused_and_clears_nothing(self):
        # Deterministic version of the race: the other reclaimer wins the claim first, so the
        # loser finds no file to remove, is refused, and launches nothing.
        backend = FakeBackend(lambda profile: {'profile': profile})
        first = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first.get()
        self.now[0] += STALE_CLAIM_SECONDS + 1
        loser = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        winner = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        winner.get()                       # the winner took the freed slot first
        with self.assertRaises(FetchError):
            loser.get()                    # now it sees a fresh claim, not a stale one
        self.assertEqual(len(backend.opened), 2)
        # A claim we never held is not ours to release.
        self.assertFalse(release_lock(self.root, 'standard', id(loser)))
