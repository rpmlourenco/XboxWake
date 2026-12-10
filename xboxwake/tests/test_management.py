from copy import deepcopy
import unittest
import threading
from unittest.mock import patch
from xboxwake.options import MemoryOptions, SupervisorOptions, StoreError
from xboxwake.runtime import Runtime
from test_xboxwake import options
from test_discovery import probe


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.now=0
        self.store=MemoryOptions(options())
        self.runtime=Runtime(options(),self.store,clock=lambda:self.now)

    def verified(self):
        self.runtime.action("discovery/start",{"computer":"pc"})
        self.now=4
        self.runtime.observe(probe())
        session=self.runtime.discovery.id
        ident=next(iter(self.runtime.discovery.candidates.values()))["id"]
        self.runtime.action("discovery/select",{"session":session,"candidate":ident})
        self.runtime.action("discovery/off",{"session":session})
        self.now=10
        self.runtime.observe(probe(seq=192))
        return session

    def test_new_controller_is_not_wake_target_before_verified_save(self):
        session=self.verified()
        self.assertEqual(len(self.runtime.config.controllers),1)
        self.runtime.action("controllers/add",{"session":session,"name":"Comando da sala"})
        self.assertEqual(len(self.runtime.config.controllers),2)
        self.assertEqual(len(self.store.options["controllers"]),2)
        self.assertEqual(self.runtime.config.controllers[-1].computer,"pc")
        self.assertEqual(self.runtime.discovery.phase,"idle")

    def test_unverified_or_invalid_save_cannot_change_existing_configuration(self):
        self.runtime.action("discovery/start",{"computer":"pc"})
        before=deepcopy(self.store.options)
        with self.assertRaises(ValueError): self.runtime.action("controllers/add",{"session":self.runtime.discovery.id,"name":"Oops"})
        self.assertEqual(self.store.options,before)
        session=self.verified()
        with self.assertRaises(ValueError): self.runtime.action("controllers/add",{"session":session,"name":""})
        self.assertEqual(self.store.options,before)

    def test_failed_persistence_does_not_change_live_configuration(self):
        before=self.runtime.config
        with patch.object(self.store,"update",side_effect=StoreError()):
            with self.assertRaises(StoreError): self.runtime.action("settings",{"enabled":False})
        self.assertIs(self.runtime.config,before)
        self.assertTrue(self.runtime.snapshot()["enabled"])

    def test_slow_save_does_not_hold_the_capture_state_lock(self):
        entered=threading.Event();release=threading.Event()
        original=self.store.update
        def slow(change):
            entered.set()
            release.wait(2)
            return original(change)
        with patch.object(self.store,"update",side_effect=slow):
            thread=threading.Thread(target=lambda:self.runtime.action("settings",{"minimum_wol_interval_seconds":2}))
            thread.start()
            try:
                self.assertTrue(entered.wait(1))
                available=self.runtime.lock.acquire(blocking=False)
                self.assertTrue(available)
                if available:self.runtime.lock.release()
                self.assertEqual(self.runtime.capture_plan()[0].minimum_interval,1)
            finally:
                release.set();thread.join(2)
        self.assertEqual(self.runtime.config.minimum_interval,2)

    def test_edit_toggle_and_delete_are_persisted_without_restart(self):
        address=self.runtime.config.controllers[0].mac
        self.runtime.action("controllers/update",{"address":address,"name":"Sala","enabled":False})
        self.assertFalse(self.runtime.config.controllers[0].enabled)
        self.assertEqual(self.runtime.config.controllers[0].name,"Sala")
        self.runtime.action("controllers/delete",{"address":address})
        self.assertFalse(self.runtime.config.controllers)

    def test_computer_ids_are_generated_and_referenced_computers_cannot_be_removed(self):
        with self.assertRaises(ValueError): self.runtime.action("computers/delete",{"id":"pc"})
        self.runtime.action("computers/save",{"name":"PC do escritório","mac":"02:00:00:00:00:02"})
        self.assertIn("pc_do_escritorio",self.runtime.config.computers)
        self.runtime.action("computers/delete",{"id":"pc_do_escritorio"})
        self.assertEqual(len(self.runtime.config.computers),1)

    def test_activity_and_discovery_memory_are_bounded(self):
        for number in range(1000): self.runtime.record(str(number))
        self.assertEqual(len(self.runtime.events),32)

    def test_settings_validate_and_disabling_cancels_scan(self):
        self.runtime.action("discovery/start",{"computer":"pc"})
        self.runtime.action("settings",{"enabled":False})
        self.assertEqual(self.runtime.discovery.phase,"idle")
        with self.assertRaises(ValueError): self.runtime.action("discovery/start",{"computer":"pc"})

    def test_supervisor_store_only_uses_own_endpoints_and_preserves_current_options(self):
        store=SupervisorOptions("never-log")
        source=options();source["channel"]=36;source["silence_seconds"]=12
        with patch.object(store,"request",side_effect=[{"options":source},{}]) as request:
            saved=store.update(lambda current:current.update(log_level="warning"))
        self.assertEqual(saved["channel"],36)
        self.assertNotIn("silence_seconds",saved)
        self.assertEqual(request.call_args_list[0].args,("GET","/addons/self/info"))
        self.assertEqual(request.call_args_list[1].args[1],"/addons/self/options")


class PersistencePrivacyTests(unittest.TestCase):
    def test_supervisor_failure_does_not_expose_credentials(self):
        store=SupervisorOptions("private-sentinel")
        with patch("xboxwake.options.urlopen",side_effect=OSError("private-sentinel")):
            with self.assertRaises(StoreError) as error:store.port()
        self.assertNotIn("private-sentinel",str(error.exception))

    def test_control_characters_in_device_names_are_rejected(self):
        data=options();data["controllers"][0]["name"]="Name\nforged log entry"
        from xboxwake.config import Config
        with self.assertRaises(ValueError):Config.load(data)
