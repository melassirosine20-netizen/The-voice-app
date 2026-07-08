"""
main.py
Kivy Android app entry point.

Wires the UI (voicegen.kv) to the ported logic in gemini_client.py,
voice_engine.py, and storage_utils.py. All network + TTS + file work
runs on a background thread; only Clock-scheduled callbacks touch
Kivy widgets, since Kivy is not thread-safe otherwise.
"""

import os
import shutil
import tempfile
import threading
import traceback

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.screenmanager import Screen
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import ObjectProperty

from gemini_client import GeminiClient, GeminiError
import voice_engine
import storage_utils

try:
    from android.permissions import request_permissions, Permission  # noqa
    ON_ANDROID = True
except ImportError:
    ON_ANDROID = False

try:
    from plyer import share as plyer_share
except ImportError:
    plyer_share = None


def show_popup(title, message):
    content = BoxLayout(orientation="vertical", padding="12dp", spacing="10dp")
    content.add_widget(Label(text=message, halign="center"))
    popup = Popup(title=title, content=content, size_hint=(0.85, 0.4))
    from kivy.uix.button import Button
    btn = Button(text="OK", size_hint_y=None, height="44dp")
    content.add_widget(btn)
    btn.bind(on_release=popup.dismiss)
    popup.open()
    return popup


class MainScreen(Screen):
    script_input = ObjectProperty(None)
    voice_spinner = ObjectProperty(None)
    progress_bar = ObjectProperty(None)
    status_label = ObjectProperty(None)
    generate_btn = ObjectProperty(None)

    def on_pre_enter(self):
        app = App.get_running_app()
        labels = [label for label, _ in voice_engine.VOICE_OPTIONS]
        self.voice_spinner.values = labels
        if not self.voice_spinner.text or self.voice_spinner.text not in labels:
            last_voice = app.settings.get("last_voice", "")
            self.voice_spinner.text = last_voice if last_voice in labels else labels[0]

    def set_status(self, text):
        self.status_label.text = text

    def set_progress(self, value):
        self.progress_bar.value = value

    def set_busy(self, busy):
        self.generate_btn.disabled = busy
        self.generate_btn.text = "Generating..." if busy else "Generate Voice-Over"

    def on_generate_pressed(self):
        app = App.get_running_app()
        script_text = self.script_input.text.strip()

        if not script_text:
            show_popup("Missing script", "Please enter or paste a narration script first.")
            return

        api_key = app.settings.get("api_key", "").strip()
        if not api_key:
            show_popup("Missing API key", "Add your Gemini API key in Settings before generating.")
            return

        voice_label = self.voice_spinner.text
        voice_map = dict(voice_engine.VOICE_OPTIONS)
        voice_id = voice_map.get(voice_label)
        if not voice_id:
            show_popup("Voice error", "Please select a voice.")
            return

        app.settings["last_voice"] = voice_label
        storage_utils.save_settings(app.user_data_dir, app.settings)

        self.set_busy(True)
        self.set_progress(0)
        self.set_status("Starting...")

        thread = threading.Thread(
            target=self._run_pipeline,
            args=(script_text, api_key, voice_label, voice_id),
            daemon=True,
        )
        thread.start()

    # ---- background thread work -------------------------------------

    def _run_pipeline(self, script_text, api_key, voice_label, voice_id):
        app = App.get_running_app()
        temp_dir = tempfile.mkdtemp(prefix="voicegen_")

        def ui_status(text):
            Clock.schedule_once(lambda dt: self.set_status(text), 0)

        def ui_progress(value):
            Clock.schedule_once(lambda dt: self.set_progress(value), 0)

        try:
            ui_status("Improving narration with Gemini...")
            client = GeminiClient(api_key, log=ui_status)

            def gemini_progress(done, total):
                # Gemini phase occupies 0-40% of the bar
                ui_progress(int((done / total) * 40) if total else 0)
                ui_status(f"Improving narration ({done}/{total})...")

            improved_text = client.improve_narration(script_text, progress_cb=gemini_progress)

            ui_status("Splitting narration into blocks...")
            blocks = voice_engine.split_into_blocks(improved_text)
            if not blocks:
                raise RuntimeError("No narration blocks were produced from this script.")

            def audio_progress(done, total):
                # TTS phase occupies 40-90% of the bar
                ui_progress(40 + int((done / total) * 50) if total else 40)
                ui_status(f"Generating audio ({done}/{total} blocks)...")

            ui_status(f"Generating audio with {voice_label}...")
            file_paths = voice_engine.generate_all_audio(
                blocks, voice_id, temp_dir, progress_cb=audio_progress
            )

            ui_status("Merging audio blocks...")
            ui_progress(92)

            output_dir = storage_utils.get_output_dir(app.user_data_dir)
            os.makedirs(output_dir, exist_ok=True)
            index = 1
            while True:
                candidate = os.path.join(output_dir, f"voiceover_{index:03d}.mp3")
                if not os.path.exists(candidate):
                    break
                index += 1
            final_path = candidate

            voice_engine.merge_mp3_files(file_paths, final_path)

            storage_utils.add_history_entry(
                app.user_data_dir, final_path, voice_label, len(improved_text)
            )

            ui_progress(100)
            ui_status(f"Done! Saved as {os.path.basename(final_path)}")
            Clock.schedule_once(lambda dt: self._on_success(final_path), 0)

        except GeminiError as e:
            Clock.schedule_once(lambda dt: self._on_failure(f"Gemini API error:\n{e}"), 0)
        except Exception as e:
            traceback.print_exc()
            Clock.schedule_once(lambda dt: self._on_failure(f"Generation failed:\n{e}"), 0)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
            Clock.schedule_once(lambda dt: self.set_busy(False), 0)

    def _on_success(self, final_path):
        show_popup("Success", f"Voice-over saved:\n{os.path.basename(final_path)}")

    def _on_failure(self, message):
        self.set_status("Failed. See error for details.")
        self.set_progress(0)
        show_popup("Error", message)


class SettingsScreen(Screen):
    api_key_input = ObjectProperty(None)

    def on_pre_enter(self):
        app = App.get_running_app()
        self.api_key_input.text = app.settings.get("api_key", "")

    def save_settings(self):
        app = App.get_running_app()
        app.settings["api_key"] = self.api_key_input.text.strip()
        storage_utils.save_settings(app.user_data_dir, app.settings)
        show_popup("Saved", "Settings saved.")


class HistoryScreen(Screen):
    history_list = ObjectProperty(None)

    def on_pre_enter(self):
        self.refresh()

    def refresh(self):
        app = App.get_running_app()
        history = storage_utils.clear_missing_history(app.user_data_dir)
        self.history_list.clear_widgets()

        if not history:
            self.history_list.add_widget(Label(
                text="No voice-overs generated yet.",
                size_hint_y=None,
                height="44dp",
                color=(0.5, 0.53, 0.58, 1),
            ))
            return

        for entry in history:
            row = self._build_row(entry)
            self.history_list.add_widget(row)

    def _build_row(self, entry):
        from kivy.factory import Factory
        row = Factory.HistoryRow()
        row.filename = entry.get("filename", "")
        row.voice = entry.get("voice", "")
        row.created_at = entry.get("created_at", "")
        row.characters = entry.get("characters", 0)

        from kivy.uix.button import Button
        from kivy.uix.boxlayout import BoxLayout as KBoxLayout

        wrapper = KBoxLayout(orientation="vertical", size_hint_y=None, height="90dp", spacing="4dp")
        wrapper.add_widget(row)

        share_btn = Button(text="Share / Open", size_hint_y=None, height="30dp")
        filepath = entry.get("filepath", "")
        share_btn.bind(on_release=lambda *_: self._share_file(filepath))
        wrapper.add_widget(share_btn)

        return wrapper

    def _share_file(self, filepath):
        if not filepath or not os.path.isfile(filepath):
            show_popup("Not found", "This file no longer exists.")
            return
        if plyer_share is not None:
            try:
                plyer_share.share(filepath=filepath, title="Share voice-over")
                return
            except Exception:
                pass
        show_popup("File location", filepath)


class VoiceGenApp(App):
    def build(self):
        # Kivy auto-loads voicegen.kv (matching this class name) before
        # build() runs, which already constructs the ScreenManager and
        # its three screens as defined at the top of that file. We only
        # need to prepare app-level state here and let self.root stand.
        if ON_ANDROID:
            request_permissions([
                Permission.INTERNET,
            ])

        self.settings = storage_utils.load_settings(self.user_data_dir)
        return None


if __name__ == "__main__":
    VoiceGenApp().run()
