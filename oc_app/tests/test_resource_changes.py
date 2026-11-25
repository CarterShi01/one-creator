from __future__ import annotations

import asyncio
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from oc_app.platform.resource_changes import (
    ChangePublisher,
    ResourceChange,
    StreamResyncRequired,
)


class ResourceChangeValidationTests(unittest.TestCase):
    def test_supported_resources_and_unicode_file_refs(self) -> None:
        publisher = ChangePublisher()
        self.addCleanup(publisher.close)
        resources = (
            "message",
            "work",
            "project",
            "space",
            "team",
            "account",
            "information",
            "resident",
            "system",
        )
        for ordinal, resource in enumerate(resources, 1):
            event = publisher.publish(resource, "space:项目/notes with spaces/😀.md")
            self.assertEqual(event.ordinal, ordinal)
            self.assertEqual(event.resource, resource)
        self.assertEqual(publisher.publish("space", "x" * 4096).ordinal, 10)

    def test_invalid_identity_does_not_consume_an_ordinal(self) -> None:
        # The composition root registers the kinds; "unknown" is not one of them.
        publisher = ChangePublisher(kinds={"message", "space"})
        self.addCleanup(publisher.close)
        invalid = (
            ("unknown", "x"),
            ("Message", "x"),
            ("", "x"),
            (None, "x"),
            ([], "x"),
            ("message", ""),
            ("message", None),
            ("message", 1),
            ("message", "x" * 4097),
            ("space", "a\x00b"),
            ("space", "a\nb"),
            ("space", "a\tb"),
            ("space", "a\x7fb"),
            ("space", "a\u0085b"),
            ("space", "a\ud800b"),
        )
        for resource, resource_id in invalid:
            with self.subTest(resource=resource, resource_id=repr(resource_id)):
                with self.assertRaises(ValueError):
                    publisher.publish(resource, resource_id)
        self.assertEqual(publisher.publish("message", "valid").ordinal, 1)

    def test_scope_is_deeply_frozen_and_hidden_from_repr(self) -> None:
        publisher = ChangePublisher()
        self.addCleanup(publisher.close)
        original = {
            "owner": "private-owner-marker",
            "project": {"members": ["alice"], "enabled": True},
        }
        event = publisher.publish("work", "task:1", scope=original)
        original["project"]["members"].append("bob")
        original["owner"] = "changed"
        self.assertEqual(event.scope["owner"], "private-owner-marker")
        self.assertEqual(event.scope["project"]["members"], ("alice",))
        self.assertNotIn("private-owner-marker", repr(event))
        with self.assertRaises(TypeError):
            event.scope["owner"] = "other"
        with self.assertRaises(TypeError):
            event.scope["project"]["enabled"] = False
        with self.assertRaises(FrozenInstanceError):
            event.resource_id = "other"
        with self.assertRaises(FrozenInstanceError):
            del event.ordinal
        tuple_event = publisher.publish(
            "work", "task:2", scope=("private", {"owner": ["alice"]})
        )
        self.assertEqual(tuple_event.scope[1]["owner"], ("alice",))

    def test_invalid_scope_is_explicitly_rejected(self) -> None:
        publisher = ChangePublisher()
        self.addCleanup(publisher.close)
        cyclic = {}
        cyclic["self"] = cyclic
        for scope in (
            [],
            "private",
            {1: "owner"},
            {"owner": object()},
            {"members": {"alice"}},
            {"number": float("nan")},
            {"number": float("inf")},
            cyclic,
        ):
            with self.subTest(scope_type=type(scope).__name__):
                with self.assertRaises(ValueError):
                    publisher.publish("work", "task:1", scope=scope)
        self.assertEqual(publisher.publish("work", "task:1").ordinal, 1)

    def test_direct_events_are_also_validated_and_immutable(self) -> None:
        source = {"members": ["alice"]}
        event = ResourceChange("team", "team:1", 1, source)
        source["members"].append("bob")
        self.assertEqual(event.scope["members"], ("alice",))
        for ordinal in (0, -1, True, 1.5):
            with self.subTest(ordinal=ordinal):
                with self.assertRaises(ValueError):
                    ResourceChange("team", "team:1", ordinal)

    def test_subscribe_requires_a_running_loop(self) -> None:
        publisher = ChangePublisher()
        self.addCleanup(publisher.close)
        with self.assertRaises(RuntimeError):
            publisher.subscribe()

    def test_closed_event_loop_does_not_break_publication(self) -> None:
        publisher = ChangePublisher()
        self.addCleanup(publisher.close)
        loop = asyncio.new_event_loop()

        async def subscribe():
            return publisher.subscribe()

        try:
            subscriber = loop.run_until_complete(subscribe())
        finally:
            loop.close()
        with self.assertLogs("oc_app.platform.resource_changes", level="WARNING") as logs:
            event = publisher.publish(
                "message",
                "sensitive-resource-id",
                scope={"owner": "sensitive-owner"},
            )
        self.assertEqual(event.ordinal, 1)
        self.assertEqual(len(publisher._subscribers), 0)
        self.assertTrue(subscriber._closed)
        self.assertFalse(subscriber._queue)
        self.assertFalse(subscriber._wake_scheduled)
        self.assertNotIn("sensitive-resource-id", "\n".join(logs.output))
        self.assertNotIn("sensitive-owner", "\n".join(logs.output))
        self.assertEqual(publisher.publish("message", "next").ordinal, 2)


class ResourceChangeAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.publisher = ChangePublisher()
        self.addCleanup(self.publisher.close)

    async def test_async_delivery_and_context_unsubscribe(self) -> None:
        subscriber = self.publisher.subscribe()
        async with subscriber:
            self.assertIs(subscriber.__aiter__(), subscriber)
            event = self.publisher.publish("message", "message:1")
            self.assertIs(await asyncio.wait_for(anext(subscriber), 1), event)
        self.assertEqual(len(self.publisher._subscribers), 0)
        with self.assertRaises(StopAsyncIteration):
            await anext(subscriber)
        subscriber.close()

    async def test_context_exception_still_unsubscribes(self) -> None:
        subscriber = self.publisher.subscribe()
        with self.assertRaisesRegex(ValueError, "test failure"):
            async with subscriber:
                raise ValueError("test failure")
        self.assertEqual(len(self.publisher._subscribers), 0)

    async def test_no_history_and_application_instance_isolation(self) -> None:
        other = ChangePublisher()
        self.addCleanup(other.close)
        self.publisher.publish("message", "before-subscription")
        left = self.publisher.subscribe()
        right = other.subscribe()
        async with left, right:
            left_read = asyncio.create_task(anext(left))
            right_read = asyncio.create_task(anext(right))
            await asyncio.sleep(0)
            self.assertFalse(left_read.done())
            self.assertFalse(right_read.done())
            right_event = other.publish("message", "other-instance")
            self.assertIs(await asyncio.wait_for(right_read, 1), right_event)
            self.assertEqual(right_event.ordinal, 1)
            self.assertFalse(left_read.done())
            left_event = self.publisher.publish("message", "after-subscription")
            self.assertIs(await asyncio.wait_for(left_read, 1), left_event)
            self.assertEqual(left_event.ordinal, 2)

    async def test_worker_threads_observe_one_publication_order(self) -> None:
        workers = 4
        per_worker = 40
        count = workers * per_worker
        first = self.publisher.subscribe(capacity=count)
        second = self.publisher.subscribe(capacity=count)
        barrier = threading.Barrier(workers)

        def produce(worker):
            barrier.wait(timeout=5)
            return [
                self.publisher.publish("work", f"task:{worker}:{index}")
                for index in range(per_worker)
            ]

        async with first, second:
            # Intentionally hold the loop while workers publish the entire burst.
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(produce, worker) for worker in range(workers)]
                returned = [
                    event
                    for future in futures
                    for event in future.result(timeout=10)
                ]
            received_first = [
                await asyncio.wait_for(anext(first), 1) for _ in range(count)
            ]
            received_second = [
                await asyncio.wait_for(anext(second), 1) for _ in range(count)
            ]
            expected = sorted(returned, key=lambda event: event.ordinal)
            self.assertEqual(received_first, expected)
            self.assertEqual(received_second, expected)
            self.assertEqual(
                [event.ordinal for event in received_first],
                list(range(1, count + 1)),
            )
            self.assertEqual(len({event.resource_id for event in returned}), count)

    async def test_repeated_worker_wakeups_do_not_lose_events(self) -> None:
        async with self.publisher.subscribe() as subscriber:
            for index in range(25):
                read = asyncio.create_task(anext(subscriber))
                await asyncio.sleep(0)
                event = await asyncio.to_thread(
                    self.publisher.publish, "space", f"file:{index}"
                )
                self.assertIs(await asyncio.wait_for(read, 1), event)

    async def test_pending_wakeup_stays_bounded_even_if_data_is_read_first(self) -> None:
        loop = asyncio.get_running_loop()
        subscriber = self.publisher.subscribe(capacity=64)
        async with subscriber:
            with patch.object(
                loop, "call_soon_threadsafe", wraps=loop.call_soon_threadsafe
            ) as schedule:
                # These reads complete inline, before the queued wake callback.
                for index in range(40):
                    event = self.publisher.publish("work", f"task:{index}")
                    self.assertIs(await anext(subscriber), event)
                self.assertEqual(schedule.call_count, 1)
                self.assertTrue(subscriber._wake_scheduled)
                self.assertEqual(len(subscriber._queue), 0)
                read = asyncio.create_task(anext(subscriber))
                await asyncio.sleep(0)
                event = self.publisher.publish("work", "final")
                self.assertIs(await asyncio.wait_for(read, 1), event)

    async def test_overflow_discards_history_and_only_closes_affected_stream(self) -> None:
        slow = self.publisher.subscribe(capacity=2)
        healthy = self.publisher.subscribe(capacity=4)
        async with slow, healthy:
            events = [
                self.publisher.publish("message", f"message:{index}")
                for index in range(3)
            ]
            self.assertTrue(slow._closed)
            self.assertEqual(len(slow._queue), 0)
            self.assertNotIn(slow, self.publisher._subscribers)
            self.assertIn(healthy, self.publisher._subscribers)
            with self.assertRaises(StreamResyncRequired):
                await anext(slow)
            with self.assertRaises(StopAsyncIteration):
                await anext(slow)
            self.assertEqual(
                [await anext(healthy) for _ in events],
                events,
            )
            next_event = self.publisher.publish("message", "message:next")
            self.assertIs(await anext(healthy), next_event)

    async def test_overflow_bounds_queue_and_scheduled_wakeups(self) -> None:
        loop = asyncio.get_running_loop()
        subscriber = self.publisher.subscribe(capacity=4)
        with patch.object(
            loop, "call_soon_threadsafe", wraps=loop.call_soon_threadsafe
        ) as schedule:
            for index in range(1000):
                self.publisher.publish("space", f"file:{index}")
                self.assertLessEqual(len(subscriber._queue), 4)
            self.assertEqual(schedule.call_count, 1)
        self.assertEqual(len(subscriber._queue), 0)
        self.assertEqual(len(self.publisher._subscribers), 0)
        with self.assertRaises(StreamResyncRequired):
            await asyncio.wait_for(anext(subscriber), 1)

    async def test_overflow_wakes_a_pending_reader(self) -> None:
        subscriber = self.publisher.subscribe(capacity=1)
        read = asyncio.create_task(anext(subscriber))
        await asyncio.sleep(0)
        self.publisher.publish("work", "task:1")
        self.publisher.publish("work", "task:2")
        with self.assertRaises(StreamResyncRequired):
            await asyncio.wait_for(read, 1)

    async def test_subscription_close_from_worker_wakes_waiter(self) -> None:
        subscriber = self.publisher.subscribe()
        read = asyncio.create_task(anext(subscriber))
        await asyncio.sleep(0)
        await asyncio.to_thread(subscriber.close)
        with self.assertRaises(StopAsyncIteration):
            await asyncio.wait_for(read, 1)
        subscriber.close()
        self.assertEqual(len(self.publisher._subscribers), 0)

    async def test_close_discards_queued_events(self) -> None:
        subscriber = self.publisher.subscribe()
        self.publisher.publish("message", "queued")
        subscriber.close()
        self.assertEqual(len(subscriber._queue), 0)
        with self.assertRaises(StopAsyncIteration):
            await anext(subscriber)

    async def test_cancellation_unsubscribes_without_hanging(self) -> None:
        subscriber = self.publisher.subscribe()
        read = asyncio.create_task(anext(subscriber))
        await asyncio.sleep(0)
        read.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await read
        self.assertTrue(subscriber._closed)
        self.assertEqual(len(self.publisher._subscribers), 0)
        self.publisher.publish("message", "after-cancellation")
        self.assertEqual(len(subscriber._queue), 0)
        with self.assertRaises(StopAsyncIteration):
            await anext(subscriber)

    async def test_publisher_close_wakes_all_waiters_and_is_idempotent(self) -> None:
        subscribers = [self.publisher.subscribe() for _ in range(3)]
        reads = [asyncio.create_task(anext(subscriber)) for subscriber in subscribers]
        await asyncio.sleep(0)
        await asyncio.to_thread(self.publisher.close)
        for read in reads:
            with self.assertRaises(StopAsyncIteration):
                await asyncio.wait_for(read, 1)
        self.publisher.close()
        self.assertEqual(len(self.publisher._subscribers), 0)
        with self.assertRaises(RuntimeError):
            self.publisher.publish("message", "after-close")
        with self.assertRaises(RuntimeError):
            self.publisher.subscribe()

    async def test_invalid_capacity(self) -> None:
        for capacity in (0, -1, True, 1.5, None):
            with self.subTest(capacity=capacity):
                with self.assertRaises(ValueError):
                    self.publisher.subscribe(capacity=capacity)
        self.assertEqual(len(self.publisher._subscribers), 0)

    async def test_concurrent_reads_are_rejected_without_canceling_original(self) -> None:
        subscriber = self.publisher.subscribe()
        async with subscriber:
            read = asyncio.create_task(anext(subscriber))
            await asyncio.sleep(0)
            with self.assertRaises(RuntimeError):
                await anext(subscriber)
            event = self.publisher.publish("message", "message:1")
            self.assertIs(await asyncio.wait_for(read, 1), event)

    async def test_cross_loop_consumption_is_rejected(self) -> None:
        subscriber = self.publisher.subscribe()
        async with subscriber:
            def read_on_other_loop():
                return asyncio.run(anext(subscriber))

            with self.assertRaises(RuntimeError):
                await asyncio.to_thread(read_on_other_loop)
            event = self.publisher.publish("message", "owning-loop")
            self.assertIs(await anext(subscriber), event)

    async def test_scheduling_failure_expires_subscriber_without_failing_write(self) -> None:
        loop = asyncio.get_running_loop()
        subscriber = self.publisher.subscribe()
        with patch.object(
            loop, "call_soon_threadsafe", side_effect=RuntimeError("loop unavailable")
        ):
            with self.assertLogs(
                "oc_app.platform.resource_changes", level="WARNING"
            ) as logs:
                event = self.publisher.publish("message", "private-message")
        self.assertEqual(event.ordinal, 1)
        self.assertTrue(subscriber._closed)
        self.assertEqual(len(self.publisher._subscribers), 0)
        self.assertNotIn("private-message", "\n".join(logs.output))
        with self.assertRaises(StopAsyncIteration):
            await anext(subscriber)



class ResourceChangeRegistrationAndFilterTests(unittest.IsolatedAsyncioTestCase):
    def test_unregistered_bus_accepts_any_well_formed_kind(self) -> None:
        publisher = ChangePublisher()
        self.addCleanup(publisher.close)
        self.assertEqual(publisher.publish("anything", "1").resource, "anything")
        for bad in ("Bad", "", "with space"):
            with self.assertRaises(ValueError):
                publisher.publish(bad, "1")
        with self.assertRaises(ValueError):
            ChangePublisher(kinds={"Bad"})

    async def test_subscriber_receives_only_changes_it_accepts(self) -> None:
        publisher = ChangePublisher(kinds={"work", "agent"})
        self.addCleanup(publisher.close)
        seen: list[str] = []

        def mine(change):
            seen.append(change.resource_id)
            return change.resource == "work" and (change.scope or {}).get("project") == "a"

        async with publisher.subscribe(accepts=mine) as only_a, publisher.subscribe() as everything:
            publisher.publish("work", "1", scope={"project": "b"})
            publisher.publish("agent", "2")
            publisher.publish("work", "3", scope={"project": "a"})
            self.assertEqual((await anext(only_a)).resource_id, "3")
            self.assertEqual([(await anext(everything)).resource_id for _ in range(3)], ["1", "2", "3"])
            self.assertEqual(seen, ["1", "2", "3"])  # evaluated once per publication

    async def test_failing_filter_is_no_match_and_spares_other_subscribers(self) -> None:
        publisher = ChangePublisher()
        self.addCleanup(publisher.close)

        def broken(change):
            raise RuntimeError("filter bug")

        async with publisher.subscribe(accepts=broken) as failing, publisher.subscribe() as healthy:
            with self.assertLogs("oc_app.platform.resource_changes", "WARNING") as logs:
                publisher.publish("work", "1")
                publisher.publish("work", "2")
            self.assertEqual(len(logs.records), 1)  # reported once
            self.assertEqual((await anext(healthy)).resource_id, "1")
            publisher.publish("work", "3")
            failing.close()
            with self.assertRaises(StopAsyncIteration):
                await anext(failing)
        with self.assertRaises(TypeError):
            publisher.subscribe(accepts="not callable")  # type: ignore[arg-type]

if __name__ == "__main__":
    unittest.main()
