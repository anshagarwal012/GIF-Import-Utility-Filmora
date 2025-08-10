import sys
import os
import requests, pyautogui, time 
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox
)
from PyQt5.QtGui import QPixmap, QIcon, QFont
from PyQt5.QtCore import Qt, QSize, QThread, pyqtSignal

# -------------------------
# Settings
# -------------------------
TENOR_API_KEY = "LIVDSRZULELA"
FILMORA_IMPORT_FOLDER = r"C:\FilmoraAutoImport"
RESULT_LIMIT = 50
REQUEST_TIMEOUT = 10  # seconds


class GifFetcher(QThread):
    results_ready = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, query):
        super().__init__()
        self.query = query

    def run(self):
        url = f"https://g.tenor.com/v1/search?q={self.query}&key={TENOR_API_KEY}&limit={RESULT_LIMIT}&media_filter=gif,tinygif"
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
        except Exception as e:
            self.error.emit(f"Failed to fetch GIFs: {e}")
            return

        data = resp.json()
        results = []
        for result in data.get("results", []):
            media = result.get("media", None)
            if isinstance(media, list) and media:
                media_formats = media[0]
            elif isinstance(media, dict):
                media_formats = media
            else:
                continue

            gif_info = media_formats.get("gif")
            preview_info = media_formats.get("tinygif") or gif_info

            if not gif_info:
                continue

            gif_url = gif_info.get("url")
            preview_url = preview_info.get("url") if preview_info else gif_url

            if gif_url:
                results.append((gif_url, preview_url))
        self.results_ready.emit(results)


class PreviewLoader(QThread):
    preview_ready = pyqtSignal(int, object)

    def __init__(self, index, url):
        super().__init__()
        self.index = index
        self.url = url

    def run(self):
        try:
            resp = requests.get(self.url, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            data = resp.content
            pixmap = QPixmap()
            pixmap.loadFromData(data)
            self.preview_ready.emit(self.index, pixmap)
        except Exception:
            pass


class GifSearchApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🎬 Tenor GIF Search → Filmora")
        # self.showMaximized()
        self.resize(1400, 800)

        self.fetcher = None
        self.loaders = []
        self.gif_results = []

        layout = QVBoxLayout()

        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("🔍 Search GIFs... (press Enter)")
        self.search_box.returnPressed.connect(self.search_gifs)
        self.search_box.setFont(QFont("Arial", 16))
        self.search_box.setFixedHeight(40)
        layout.addWidget(self.search_box)

        self.gif_list = QListWidget()
        self.gif_list.setViewMode(QListWidget.IconMode)
        self.gif_list.setResizeMode(QListWidget.Adjust)
        self.gif_list.setSpacing(10)
        self.gif_list.setMovement(QListWidget.Static)
        self.gif_list.setIconSize(QSize(250,250))
        self.gif_list.itemDoubleClicked.connect(self.import_to_filmora)
        layout.addWidget(self.gif_list)

        self.setLayout(layout)

    def search_gifs(self):
        query = self.search_box.text().strip()
        if not query:
            return

        self.search_box.setDisabled(True)
        self.gif_list.clear()
        self.gif_results.clear()

        if self.fetcher and self.fetcher.isRunning():
            QMessageBox.information(self, "Please wait", "Previous search still running.")
            return

        self.fetcher = GifFetcher(query)
        self.fetcher.results_ready.connect(self.display_results)
        self.fetcher.error.connect(self.show_error)
        self.fetcher.finished.connect(lambda: self.search_box.setDisabled(False))
        self.fetcher.start()

    def display_results(self, results):
        self.gif_results = results
        for i, (gif_url, preview_url) in enumerate(results):
            item = QListWidgetItem()
            item.setSizeHint(QSize(250,250))
            self.gif_list.addItem(item)

            loader = PreviewLoader(i, preview_url or gif_url)
            loader.preview_ready.connect(self.set_item_icon)
            loader.finished.connect(lambda l=loader: self.cleanup_loader(l))
            self.loaders.append(loader)
            loader.start()

    def set_item_icon(self, index, pixmap):
        item = self.gif_list.item(index)
        if item:
            icon = QIcon(pixmap.scaled(self.gif_list.iconSize(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            item.setIcon(icon)

    def cleanup_loader(self, loader):
        if loader in self.loaders:
            self.loaders.remove(loader)
        loader.deleteLater()

    def show_error(self, message):
        QMessageBox.critical(self, "Error", message)
        self.search_box.setDisabled(False)

    def import_to_filmora(self, item):
        index = self.gif_list.row(item)
        gif_url = self.gif_results[index][0]

        try:
            resp = requests.get(gif_url, stream=True, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to download GIF: {e}")
            return

        if not os.path.exists(FILMORA_IMPORT_FOLDER):
            os.makedirs(FILMORA_IMPORT_FOLDER)

        filename = os.path.basename(gif_url.split("?")[0])
        filepath = os.path.join(FILMORA_IMPORT_FOLDER, filename)

        with open(filepath, "wb") as f:
            for chunk in resp.iter_content(8192):
                if chunk:
                    f.write(chunk)

        # QMessageBox.information(self, "Imported", f"✅ GIF saved to: {filepath}")
        time.sleep(0.5) 
        pyautogui.keyDown('alt')
        pyautogui.press('tab')
        pyautogui.keyUp('alt')
        
    def closeEvent(self, event):
        if self.fetcher and self.fetcher.isRunning():
            self.fetcher.quit()
            self.fetcher.wait(2000)
        for loader in self.loaders:
            if loader.isRunning():
                loader.quit()
                loader.wait(2000)
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = GifSearchApp()
    window.show()
    sys.exit(app.exec_())
