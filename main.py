import os
import threading
from kivy.app import App
from kivy.clock import Clock
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.scatter import Scatter
from kivy.uix.stencilview import StencilView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.popup import Popup
from kivy.core.window import Window

from storage_helper import IMAGE_EXTS, populate_system_samples
from db_helper import init_writable_db, load_all_colors, analyze_and_store_image

Window.clearcolor = (0.12, 0.12, 0.15, 1)


class ClippedScatter(Scatter):
    def on_size(self, *args):
        if self.children:
            self.children[0].size = self.size


class ImageViewerApp(App):
    def prev_image(self, instance=None):
        if self.images:
            self.current_index = (self.current_index - 1) % len(self.images)
            self.show_image()

    def next_image(self, instance=None):
        if self.images:
            self.current_index = (self.current_index + 1) % len(self.images)
            self.show_image()

    def build(self):
        self.images = []
        self.current_index = 0
        self.color_info = {}
        self.slideshow_event = None
        self.db_path = init_writable_db(self.user_data_dir)

        root = BoxLayout(orientation="vertical", padding=10, spacing=8)

        viewer_area = StencilView()
        self.scatter = ClippedScatter(
            do_rotation=False,
            scale_min=0.5,
            scale_max=6.0,
            auto_bring_to_front=False
        )
        self.img = Image(source="", allow_stretch=True, keep_ratio=True)
        self.scatter.add_widget(self.img)
        viewer_area.add_widget(self.scatter)

        viewer_area.bind(size=self._update_scatter_size, pos=self._update_scatter_pos)
        root.add_widget(viewer_area)

        self.lbl = Label(text="Starting viewer...", size_hint_y=None, height=28, color=(1, 1, 1, 1))
        root.add_widget(self.lbl)

        self.color_lbl = Label(
            text="Color Info: N/A",
            size_hint_y=None,
            height=35,
            color=(0.4, 0.85, 1, 1),
            bold=True
        )
        root.add_widget(self.color_lbl)

        # Row 1: Zoom, Slideshow (Run Pics) & Exit
        top_btn_row = BoxLayout(size_hint_y=None, height=48, spacing=6)
        top_btn_row.add_widget(Button(text="Zoom -", on_press=self.zoom_out))
        top_btn_row.add_widget(Button(text="Reset 1x", on_press=self.reset_zoom))
        top_btn_row.add_widget(Button(text="Zoom +", on_press=self.zoom_in))

        self.btn_play = Button(
            text="Run Pics",
            background_color=(0.2, 0.55, 0.9, 1),
            on_press=self.toggle_slideshow
        )
        top_btn_row.add_widget(self.btn_play)

        top_btn_row.add_widget(Button(text="Exit", background_color=(0.85, 0.25, 0.25, 1), on_press=self.exit_app))
        root.add_widget(top_btn_row)

        # Row 2: Navigation, Samples, DB Save & Folder Picker
        bottom_btn_row = BoxLayout(size_hint_y=None, height=52, spacing=6)
        bottom_btn_row.add_widget(Button(text="Prev", on_press=self.prev_image))
        bottom_btn_row.add_widget(Button(text="Samples", on_press=self.load_samples))
        bottom_btn_row.add_widget(Button(text="Save Color", background_color=(0.2, 0.7, 0.4, 1), on_press=self.analyze_and_save_color))
        bottom_btn_row.add_widget(Button(text="Folder", on_press=self.open_folder))
        bottom_btn_row.add_widget(Button(text="Next", on_press=self.next_image))
        root.add_widget(bottom_btn_row)

        self._load_db()
        self.load_samples()

        return root

    def _set_status_threadsafe(self, msg):
        Clock.schedule_once(lambda dt: setattr(self.lbl, "text", msg))

    def on_start(self):
        self.request_android_storage_permissions()

    def request_android_storage_permissions(self):
        if platform == "android":
            try:
                from android.permissions import request_permissions, Permission
                perms = [
                    Permission.READ_EXTERNAL_STORAGE,
                    Permission.WRITE_EXTERNAL_STORAGE,
                ]
                if hasattr(Permission, "READ_MEDIA_IMAGES"):
                    perms.append(Permission.READ_MEDIA_IMAGES)
                request_permissions(perms)
            except Exception as e:
                self.lbl.text = f"Perm Error: {e}"

    def _update_scatter_size(self, instance, value):
        self.scatter.size = value
        self.img.size = value

    def _update_scatter_pos(self, instance, value):
        self.scatter.pos = value

    def toggle_slideshow(self, instance=None):
        if self.slideshow_event is not None:
            self.slideshow_event.cancel()
            self.slideshow_event = None
            self.btn_play.text = "Run Pics"
            self.btn_play.background_color = (0.2, 0.55, 0.9, 1)
        else:
            if not self.images:
                return
            self.slideshow_event = Clock.schedule_interval(self._advance_slide, 2.5)
            self.btn_play.text = "Stop"
            self.btn_play.background_color = (0.9, 0.55, 0.15, 1)

    def _advance_slide(self, dt):
        self.next_image()

    def zoom_in(self, instance):
        self.scatter.scale = min(self.scatter.scale * 1.25, 6.0)

    def zoom_out(self, instance):
        self.scatter.scale = max(self.scatter.scale / 1.25, 0.5)

    def reset_zoom(self, instance=None):
        self.scatter.scale = 1.0
        if self.scatter.parent:
            self.scatter.pos = self.scatter.parent.pos

    def exit_app(self, instance):
        if self.slideshow_event:
            self.slideshow_event.cancel()
        App.get_running_app().stop()

    def _load_db(self):
        try:
            self.color_info = load_all_colors(self.db_path)
        except Exception as e:
            self.color_lbl.text = f"DB Read Error: {e}"

    def analyze_and_save_color(self, instance):
        if not self.images:
            return
        try:
            filename, summary = analyze_and_store_image(self.images[self.current_index], self.db_path)
            self.color_info[filename] = summary
            self.color_lbl.text = f"Saved: {summary}"
        except Exception as e:
            self.color_lbl.text = f"Analyze Error: {e}"

    def load_samples(self, instance=None):
        def on_ready(folder):
            Clock.schedule_once(lambda dt: self._refresh_folder_keep_index(folder))

        def worker():
            folder = populate_system_samples(
                self.user_data_dir,
                max_images=5,
                on_progress=self._set_status_threadsafe,
                on_image_ready=on_ready,
            )
            Clock.schedule_once(lambda dt: self._refresh_folder_keep_index(folder))

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_folder_keep_index(self, folder):
        if not os.path.exists(folder):
            return
        new_list = sorted(
            [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(IMAGE_EXTS)]
        )
        if new_list:
            was_empty = len(self.images) == 0
            self.images = new_list
            if was_empty or self.current_index >= len(self.images):
                self.current_index = 0
                self.show_image()
            else:
                filename = os.path.basename(self.images[self.current_index])
                self.lbl.text = f"{self.current_index + 1} / {len(self.images)} - {filename}"

    def open_folder(self, instance):
        self.request_android_storage_permissions()
        start_path = "/storage/emulated/0/Download" if os.path.exists("/storage/emulated/0/Download") else os.path.expanduser("~")
        content = BoxLayout(orientation="vertical", spacing=10)
        fc = FileChooserListView(
            path=start_path,
            filters=["*.png", "*.PNG", "*.jpg", "*.JPG", "*.jpeg", "*.JPEG", "*.gif", "*.GIF", "*.bmp", "*.BMP", "*.webp", "*.WEBP"],
        )
        btn_select = Button(text="Select Folder / Image", size_hint_y=None, height=50)
        content.add_widget(fc)
        content.add_widget(btn_select)

        popup = Popup(title="Select Image Folder", content=content, size_hint=(0.95, 0.9))

        def do_select(btn_instance):
            target = fc.selection[0] if fc.selection else fc.path
            folder = target if os.path.isdir(target) else os.path.dirname(target)
            self.load_images_from_folder(folder)
            popup.dismiss()

        btn_select.bind(on_press=do_select)
        popup.open()

    def load_images_from_folder(self, folder):
        try:
            self.images = sorted(
                [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(IMAGE_EXTS)]
            )
        except PermissionError:
            self.lbl.text = "Permission denied: allow Photos/Storage in Settings"
            return

        self.current_index = 0
        if self.images:
            self.show_image()
        else:
            self.lbl.text = f"No images in: {folder}"
            self.color_lbl.text = "Color Info: N/A"
            self.img.source = ""

    def show_image(self):
        if 0 <= self.current_index < len(self.images):
            self.reset_zoom()
            path = self.images[self.current_index]
            filename = os.path.basename(path)
            self.img.source = path
            self.img.reload()
            self.lbl.text = f"{self.current_index + 1} / {len(self.images)} - {filename}"

            info = self.color_info.get(filename, "Tap 'Save Color' to analyze")
            self.color_lbl.text = f"Color Info: {info}"


if __name__ == "__main__":
    ImageViewerApp().run()
