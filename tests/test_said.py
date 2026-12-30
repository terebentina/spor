"""What the user says at an awkward moment: a stop with a reason, a yes with more words, a wish while a stopped task winds down, words
while it sleeps. Every case here went wrong on 23 December 2026, found by driving a real session with a stand-in screen and model."""
import threading
import time
import unittest

from tests.session_world import Brain, FakeOverlay, Options, Quiet, el

from spor.session import bare_no
from spor.voice import YES, halts, strip_wake


def turning():
    """Steps without an end that never look stuck."""
    n = [0]

    def step():
        n[0] += 1
        return {"action": "scroll", "direction": "down" if n[0] % 2 else "up"}
    return step


class WordsTest(unittest.TestCase):
    def test_a_yes_with_more_words(self):
        for t in ("yes", "yes, send it", "yes, that's right", "of course", "yes I do", "okay, send it", "yes, go ahead and send it", "yes, please send it now", "you may", "yes, I'm sure", "yup", "Okay.", "Yes, do it", "sure, go ahead!"):
            self.assertTrue(YES.match(t), t)
        for t in ("yes, but not to Bob", "yes, only the first one", "yes, two of them", "yes, tomorrow", "yes, to Anna", "yesterday's version", "not yet", "yes, send the other one", "correct the title",
                  "Okay, don't.", "OK no.", "Okay, hold on a second.", "Sure, what does that mean?"):
            self.assertFalse(YES.match(t), t)

    def test_a_stop_with_a_reason(self):
        for t in ("stop, that's the wrong file", "stop right there", "stop everything", "stop what you're doing", "can you stop please", "you can stop now", "stop deleting my files",
                  "cancel the task", "stop. That is my private folder", "no stop, not there", "stop now, I need the computer"):
            self.assertTrue(halts(t), t)
        for t in ("stop the music", "stop after the third page", "stop using the blue one", "stop at the second heading", "cancel my subscription", "cancel that order, please", "stop the download",
                  "stop it when the page is full", "stopwatch please", "stop before you pay"):
            self.assertFalse(halts(t), t)

    def test_a_bare_no(self):
        for t in ("no", "no thanks", "never mind", "don't", "no, thank you"):
            self.assertTrue(bare_no(t), t)
        for t in ("cancel my subscription", "no, the other one", "don't lock the screen", "no, make it red"):
            self.assertFalse(bare_no(t), t)

    def test_a_sign_behind_the_name(self):
        for t in ("Hey Spor?", "Hey Spor…", "Spor -", "Spor?!"):
            self.assertEqual(strip_wake(t), (True, ""), t)
        self.assertEqual(strip_wake("Spor: open the calculator"), (True, "open the calculator"))

    def test_the_name_and_words_like_it(self):
        for t in ("Hey Spor, stop it", "hey spore stop it", "Hey, Spore. Stop it", "Spor, stop it", "Okay Spor, stop it"):
            self.assertEqual(strip_wake(t)[1].lower(), "stop it", t)
        for t in ("Um, Hey Spor, open the mail", "So, Hey Spor, open the mail", "Okay, um, Hey Spor. open the mail", "hello Spor open the mail", "Hey Spor, Hey Spor, open the mail"):
            self.assertEqual(strip_wake(t), (True, "open the mail"), t)
        for t in ("Open it", "I told you about Spor, open the mail", "Spore prints are easy to make", "Sport is on", "Hey, sport, how was school?", "Hey, sports fans", "Hey, support called", "Hey, what is for dinner?"):
            self.assertEqual(strip_wake(t), (False, t), t)


class IdleTest(Quiet):
    def heard(self, words):
        w = self.world()
        w.hear("Hey Spor, " + words)
        return [g for _, g, _ in w.started]

    def test_which_words_begin_a_task(self):
        """Cancelling something must never do the opposite of it."""
        for t in ("cancel that order, please", "cancel order 4711 on Amazon", "stop that download please", "cancel this email to Anna", "cancel book order 12", "cancel my subscription", "no, the other one",
                  "stop the server", "don't use bold"):
            self.assertEqual(self.heard(t), [t])
        for t in ("no", "no thanks", "never mind", "wake up"):
            self.assertEqual(self.heard(t), [], t)
        self.assertEqual(self.heard("stop that and open the mail for me"), ["open the mail for me"])
        self.assertEqual(self.heard("cancel that, order two pizzas"), ["order two pizzas"])


class RunningTest(Quiet):
    def running(self, **k):
        w = self.world(Brain(rest=turning(), addressed=k.pop("addressed", False), slow=k.pop("slow", 0)), loop=True, **k)
        w.put("final", "Hey Spor, go through all the pages")
        w.working(2)
        return w

    def test_a_reason_ends_it_and_starts_nothing(self):
        for early in (False, True):
            w = self.running()
            w.put("start")
            if early:
                w.put("partial", "Hey Spor, stop")
            w.put("final", "Hey Spor, stop, that's the wrong file")
            self.assertTrue(w.ends(4))
            self.assertEqual((len(w.started), w.s.history[-1]["status"]), (1, "stopped"))

    def test_a_cough_after_the_mouse(self):
        w = self.running()
        w.screen.hand = time.time() + 0.3
        self.assertTrue(w.wait(lambda: any("holding still" in x for x in w.shown()), 3))
        w.put("start")
        w.put("final", "")
        n = len(w.brain.seen)
        self.assertTrue(w.wait(lambda: len(w.brain.seen) > n + 1, 5))

    def test_a_second_stop_ends_what_was_to_follow(self):
        w = self.running()
        slow = w.screen.scroll
        w.screen.scroll = lambda *a, **k: (time.sleep(0.4), slow(*a, **k))[1]
        w.working(1)
        w.put("final", "Hey Spor, stop that and open the mail program for me")
        w.put("final", "Hey Spor, stop")
        w.ends(4)
        time.sleep(0.2)
        self.assertEqual(len(w.started), 1)

    def test_words_from_before_the_stop_start_nothing(self):
        w = self.running(addressed=True, slow=0.6)
        w.put("start")
        w.put("final", "you should take the photos from the other folder")
        time.sleep(0.4)
        w.s.stop_task("Stop button")
        time.sleep(0.9)
        self.assertEqual(len(w.started), 1)

    def test_a_wish_while_the_stopped_task_winds_down(self):
        w = self.world(options=Options(speed="fast", done_check=True), loop=True)
        begun = threading.Event()
        w.brain.plan_checks = lambda *a, **k: (begun.set(), time.sleep(0.7), ([], 0.0))[2]
        w.put("final", "Hey Spor, rewrite the letter")
        begun.wait(3)
        w.put("final", "Hey Spor, stop")
        w.put("final", "Hey Spor, count my files")
        self.assertTrue(w.wait(lambda: len(w.started) > 1, 4))
        self.assertEqual(w.started[1][1], "count my files")

    def test_going_to_sleep_lets_the_task_go_on(self):
        w = self.running()
        w.put("start")
        w.put("island_open")
        w.put("island", "go to sleep")
        w.put("island_closed")
        w.put("final", "are you coming to dinner tonight")
        n = len(w.brain.seen)
        self.assertTrue(w.wait(lambda: len(w.brain.seen) > n + 2, 4))

    def test_a_locked_screen_keeps_what_waits(self):
        w = self.running()
        w.put("final", "Hey Spor, open the mail and read the newest message")
        w.wait(lambda: w.s.queue, 2)
        w.screen.lock = True
        w.ends(5)
        self.assertEqual([h["status"] for h in w.s.history], ["screen-locked"])
        w.screen.lock = False
        w.put("final", "Hey Spor, go on")
        self.assertTrue(w.wait(lambda: len(w.started) == 2 and w.s.queue == ["open the mail and read the newest message"], 3))


class AsleepTest(Quiet):
    def test_typed_and_phone_words_are_done(self):
        w = self.world(loop=True)
        w.put("final", "Hey Spor, go to sleep")
        w.put("final", "Hey Spor, write a letter to Anna")
        w.put("final", "Hey Spor, write a note to Bob", ours=True)
        self.assertTrue(w.wait(lambda: w.started, 3))
        self.assertEqual([g for _, g, _ in w.started], ["write a note to Bob"])


class QuestionTest(Quiet):
    class Island(FakeOverlay):
        def confirm(self, text, seconds=15, also=None, stop=None, **names):
            self.asked.append(text)
            t0 = time.time()
            while time.time() - t0 < seconds and not stop.is_set():
                if also() is not None:
                    return also()
                time.sleep(0.01)
            return None

    def asked(self, seconds=6):
        w = self.world(loop=True, els=[el(1, "button", "Send"), el(2, "button", "Next")], island=self.Island(), confirm_seconds=seconds)
        w.brain.steps, w.brain.rest = [{"action": "click", "id": 1}], {"action": "done", "summary": "Done"}
        w.put("final", "Hey Spor, write the letter to Anna")
        self.assertTrue(w.wait(lambda: w.s._awaiting, 5))
        return w

    def test_what_stands_on_the_buttons_counts(self):
        for words, sent in (("Hey Spor, yes, send it", 1), ("Hey Spor, send it", 1), ("Hey Spor, don't send", 0)):
            w = self.asked()
            w.hear(words)
            w.ends()
            self.assertEqual(sum(a[0] == "click" for _, a in w.screen.at), sent, words)

    def test_asleep_a_yes_with_the_name_counts(self):
        w = self.asked()
        w.put("final", "Hey Spor, go to sleep")
        w.hear("Hey Spor, yes")
        w.ends()
        self.assertEqual(sum(a[0] == "click" for _, a in w.screen.at), 1)

    def test_another_wish_waits_behind_the_question(self):
        w = self.asked()
        w.put("final", "Hey Spor, open the mail and read the newest message")
        self.assertTrue(w.wait(lambda: w.s.queue, 2))
        self.assertTrue(w.s._awaiting)
        w.hear("Hey Spor, yes")
        self.assertTrue(w.wait(lambda: len(w.started) == 2, 4))

    def test_the_step_that_got_no_answer_waits_past_the_next_task(self):
        w = self.asked(seconds=0.5)
        w.put("final", "Hey Spor, open the mail and read the newest message")
        w.wait(lambda: len(w.s.history) == 2, 6)
        w.put("final", "Hey Spor, yes")
        self.assertTrue(w.wait(lambda: len(w.started) == 3, 3))
        self.assertIn("write the letter to Anna. You asked", w.started[2][1])


class SecondLookTest(Quiet):
    def claimed(self, *waiting):
        w = self.world(options=Options(speed="fast", done_check=True, review=True), loop=True)
        look = threading.Event()
        self.addCleanup(look.set)
        w.brain.review = lambda *a, **k: (look.wait(6), ("the title is not bold", 0.0))[1]
        w.brain.steps = [{"action": "click", "id": 1}, {"action": "done", "summary": "The letter is written."}]
        w.put("final", "Hey Spor, write the letter in bold")
        self.assertTrue(w.wait(lambda: w.s._claimed, 4))
        w.s.queue += waiting
        return w

    def test_stop_ends_it_and_what_waits(self):
        w = self.claimed("open the mail and read the newest message")
        w.put("final", "Hey Spor, stop")
        w.ends(2)
        self.assertEqual(len(w.started), 1)

    def test_the_next_wish_does_not_wait_for_the_look(self):
        w = self.claimed()
        t = time.time()
        w.put("final", "Hey Spor, open the mail and read the newest message")
        self.assertTrue(w.wait(lambda: len(w.started) == 2, 3))
        self.assertLess(time.time() - t, 1.5)
        self.assertEqual(w.s.history[0]["status"], "done-claimed")

    def test_an_error_in_what_follows_does_not_end_the_program(self):
        w = self.claimed()
        was = w.s.about_changes
        w.s.about_changes = lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device"))
        w.put("final", "Hey Spor, open the mail and read the newest message")
        self.assertTrue(w.wait(lambda: any("went wrong" in t for _, t in w.said), 3))
        w.s.about_changes = was
        self.assertTrue(w.loop.is_alive())


if __name__ == "__main__":
    unittest.main()
