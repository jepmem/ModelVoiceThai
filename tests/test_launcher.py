import io
import threading
import unittest
from unittest.mock import patch
import run_server as launcher


class LauncherTests(unittest.TestCase):
    def test_running_studio_is_reused_without_binding_another_server(self):
        with patch.object(launcher,'server_is_ready',return_value=True), \
             patch.object(launcher.webbrowser,'open') as browser, \
             patch('uvicorn.run') as run, patch('sys.stdout',new=io.StringIO()):
            self.assertEqual(launcher.launch(),0)
            browser.assert_called_once_with('http://127.0.0.1:7860')
            run.assert_not_called()

    def test_other_service_on_the_port_is_not_stopped_or_reused(self):
        with patch.object(launcher,'server_is_ready',return_value=False), \
             patch.object(launcher,'port_is_in_use',return_value=True), \
             patch.object(launcher.webbrowser,'open') as browser, \
             patch('uvicorn.run') as run,patch('sys.stdout',new=io.StringIO()):
            self.assertEqual(launcher.launch(),1)
            browser.assert_not_called();run.assert_not_called()

    def test_foreground_launch_without_opening_browser(self):
        with patch.object(launcher,'server_is_ready',return_value=False), \
             patch.object(launcher,'port_is_in_use',return_value=False), \
             patch.object(launcher.webbrowser,'open') as browser, \
             patch('uvicorn.run') as run,patch('sys.stdout',new=io.StringIO()):
            self.assertEqual(launcher.launch(open_browser=False),0)
            run.assert_called_once_with('app:app',host='127.0.0.1',port=7860,access_log=False)
            browser.assert_not_called()

    def test_browser_opens_only_after_a_successful_readiness_probe(self):
        stopped=threading.Event()
        with patch.object(launcher,'server_is_ready',side_effect=[False,True]) as ready, \
             patch.object(stopped,'wait',return_value=False),patch.object(launcher.webbrowser,'open') as browser:
            launcher.open_when_ready(stopped)
            self.assertEqual(ready.call_count,2)
            browser.assert_called_once_with(launcher.URL)

    def test_failed_start_never_opens_a_dead_page(self):
        stopped=threading.Event();stopped.set()
        with patch.object(launcher.webbrowser,'open') as browser:
            launcher.open_when_ready(stopped)
            browser.assert_not_called()


if __name__=='__main__':unittest.main()
