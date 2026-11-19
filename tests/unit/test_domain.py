import unittest
from datetime import datetime, timedelta, timezone

from pydantic import ValidationError

from imagent.contracts import Scope, StimulusEvent
from imagent.systems.character_state import AttentionAppraisal, CharacterState
from imagent.systems.cognition import InsightDraft
from imagent.systems.emotion import EmotionAppraisal, EmotionState, EmotionVector
from imagent.systems.memory import MemoryNode, RetentionState
from imagent.systems.relationship import Relationship


class DomainTests(unittest.TestCase):
    def setUp(self):
        self.scope = Scope(user_id="user-1", character_id="character-1")
        self.now = datetime(2026, 11, 19, tzinfo=timezone.utc)

    def node(self, **changes):
        values = dict(node_id="memory-1", scope=self.scope, description="用户说下周要考试",
                      created_at=self.now, updated_at=self.now)
        return MemoryNode(**(values | changes))

    def test_time_is_aware_and_normalized_to_beijing(self):
        node = self.node()
        self.assertEqual(node.created_at.utcoffset(), timedelta(hours=8))
        self.assertEqual(node.created_at.hour, 8)
        self.assertEqual(node, MemoryNode.model_validate_json(node.model_dump_json()))
        with self.assertRaises(ValidationError):
            self.node(created_at=datetime(2026, 11, 19))

    def test_appraisals_belong_to_their_own_system(self):
        attention = AttentionAppraisal(scope=self.scope, observation_id="ob-1", attention=0.8)
        emotion = EmotionAppraisal(scope=self.scope, observation_id="ob-1",
                                   emotional_impact=0.4, reaction=EmotionVector())
        self.assertEqual(attention.observation_id, emotion.observation_id)
        with self.assertRaises(ValidationError):
            self.node(attention=0.8)
        with self.assertRaises(ValidationError):
            self.node(emotional_impact=0.4)

    def test_memory_evidence_is_not_an_ordinary_link(self):
        self.node(type="thought", epistemic_type="inferred", evidence_ids=["m-2", "m-3"])
        for changes in (
            {"links": ["memory-1"]}, {"supersedes_id": "memory-1"},
            {"evidence_ids": ["m-2", "m-3"]},
            {"type": "thought", "evidence_ids": ["m-2", "m-2"]},
            {"valid_from": self.now, "valid_until": self.now},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                self.node(**changes)
        with self.assertRaises(ValidationError):
            InsightDraft(description="重复证据", evidence_ids=["x", "x"], confidence=0.5)

    def test_invalid_numbers_and_self_relationship_are_rejected(self):
        with self.assertRaises(ValidationError):
            EmotionVector(joy=float("nan"))
        with self.assertRaises(ValidationError):
            RetentionState(memory_id="m", scope=self.scope, initial_strength=0.5,
                           strength_after_recall=0.5, stability_days=0, anchor_at=self.now)
        with self.assertRaises(ValidationError):
            Relationship(scope=self.scope, target_actor_id="character-1", updated_at=self.now)

    def test_snapshots_do_not_share_mutable_defaults(self):
        first = CharacterState(scope=self.scope, updated_at=self.now)
        second = CharacterState(scope=self.scope, updated_at=self.now)
        first.environment["noise"] = "安静"
        self.assertEqual(second.environment, {})
        emotion = EmotionState(scope=self.scope, updated_at=self.now)
        emotion.current.joy = 0.8
        self.assertEqual(emotion.baseline.joy, 0.1)

    def test_message_stimulus_requires_the_original_message(self):
        with self.assertRaises(ValidationError):
            StimulusEvent(event_id="event-1", scope=self.scope, kind="message", origin="user",
                          event_key="message:m-1", occurred_at=self.now, created_at=self.now)
