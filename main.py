import sys
import os
import json
import numpy as np
import random
import warnings

# 屏蔽 numpy 2.0 警告
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)

import imageio
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QMenu,
                             QDialog, QVBoxLayout, QHBoxLayout,
                             QSpinBox, QPushButton)
from PyQt6.QtGui import QPixmap, QImage, QFont
from PyQt6.QtCore import Qt, QTimer, QPoint

class PetWindow(QWidget):
    # 固定尺寸
    FIXED_SIZE = 180
    # 常规可手动切换的状态
    NORMAL_STATES = ["sleep", "walk", "play"]
    # 隐藏自动触发的休息状态（不进菜单）
    BREAK_STATE = "break"

    # 鼓励文案
    ENCOURAGE_TEXT = [
        "很棒，坚持住～",
        "辛苦啦，休息一下",
        "完成就是胜利 ✨",
        "你超厉害的！",
        "继续保持状态哦"
    ]

    def __init__(self):
        super().__init__()
        self.config = self.load_config()

        # 加载全部4个视频：sleep walk play break
        self.videos = {}
        self.load_all_videos()

        self.init_window()
        self.init_video_playback()
        self.init_pomodoro()
        self.init_bubble()

        # 拖动
        self.dragging = False
        self.drag_start_pos = None

        # 默认睡觉静止
        self.current_video = "sleep"
        self.show_first_frame("sleep")

    # ===================== 气泡提示 =====================
    def init_bubble(self):
        self.bubble = QLabel(self)
        self.bubble.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.ToolTip)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.bubble.setStyleSheet("""
            QLabel{
                background-color: rgba(255,255,255,0.95);
                color: #3488eb;
                font-weight: bold;
                border-radius: 15px;
                padding: 6px 12px;
                border: 1px solid #ddd;
            }
        """)
        self.bubble.setFont(QFont("微软雅黑", 10))
        self.bubble.hide()

        self.bubble_close_timer = QTimer()
        self.bubble_close_timer.setSingleShot(True)
        self.bubble_close_timer.timeout.connect(self.bubble.hide)

    def pop_bubble_tip(self):
        tip_text = random.choice(self.ENCOURAGE_TEXT)
        self.bubble.setText(tip_text)
        self.bubble.adjustSize()
        x = self.x() + (self.width() - self.bubble.width()) // 2
        y = self.y() - self.bubble.height() - 15
        self.bubble.move(x, y)
        self.bubble.show()
        self.bubble_close_timer.start(10000)

    # ===================== 方案二：视频外置（不打包进APP） =====================
    def get_resource_path(self, filename):
        """
        方案二：视频外置
        从程序所在文件夹读取视频，不打包进APP
        """
        base_path = os.path.dirname(os.path.abspath(sys.argv[0]))
        return os.path.join(base_path, filename)

    def load_all_videos(self):
        for name in self.NORMAL_STATES + [self.BREAK_STATE]:
            self.load_single_video(name)

    def load_single_video(self, name):
        # 优先查找 mp4
        video_path = self.get_resource_path(f"{name}.mp4")
        if not os.path.exists(video_path):
            video_path = self.get_resource_path(f"{name}.mov")

        try:
            reader = imageio.get_reader(video_path, 'ffmpeg')
            frames = list(reader.iter_data())
            w, h = reader.get_meta_data()['size']
            fps = reader.get_meta_data().get('fps', 30)

            self.videos[name] = {
                "frames": frames,
                "w": w, "h": h,
                "fps": fps,
                "total": len(frames),
                "idx": 0
            }
        except Exception as e:
            print(f"加载 {name} 视频失败: {e}")
            self.videos[name] = {
                "frames": [], "w": 180, "h": 180,
                "fps": 30, "total": 0, "idx": 0
            }

    # ===================== 窗口 =====================
    def init_window(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)

        w = self.FIXED_SIZE
        h = int(w * self.videos["sleep"]["h"] / self.videos["sleep"]["w"]) if self.videos["sleep"]["w"] != 0 else self.FIXED_SIZE
        self.resize(w, h)

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.width() - self.width() - 30, screen.height() - self.height() - 30)

        self.label = QLabel(self)
        self.label.setGeometry(0, 0, w, h)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    # ===================== 视频播放 =====================
    def init_video_playback(self):
        self.video_timer = QTimer()
        self.video_timer.timeout.connect(self.next_frame)
        self.video_timer.stop()

    def show_first_frame(self, name):
        self.current_video = name
        self.video_timer.stop()
        v = self.videos[name]
        v["idx"] = 0
        if v["total"] > 0:
            self.render_frame(v["frames"][0])

    def play_video(self, name):
        # 防止重复启动
        if self.current_video == name and self.video_timer.isActive():
            return
            
        self.current_video = name
        v = self.videos[name]
        v["idx"] = 0
        if v["total"] > 0:
            self.video_timer.start(int(1000 / v["fps"]))
        else:
            self.video_timer.stop()

    def next_frame(self):
        v = self.videos[self.current_video]
        if v["total"] == 0:
            self.video_timer.stop()
            return
            
        self.render_frame(v["frames"][v["idx"]])
        v["idx"] = (v["idx"] + 1) % v["total"]

    def render_frame(self, frame):
        try:
            h, w, ch = frame.shape
            # 处理透明通道
            if ch == 3:
                # 黑色变透明
                mask = (frame[:, :, 0] < 15) & (frame[:, :, 1] < 15) & (frame[:, :, 2] < 15)
                alpha = np.where(mask, 0, 255).astype(np.uint8)
                frame = np.dstack((frame, alpha))
            
            bytes_per_line = 4 * w
            qimg = QImage(
                frame.data, w, h, bytes_per_line,
                QImage.Format.Format_RGBA8888
            )
            
            pix = QPixmap.fromImage(qimg).scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.label.setPixmap(pix)
        except Exception as e:
            pass

    # ===================== 鼠标拖动+点击菜单 =====================
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            self.drag_start_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_start_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            self.show_click_menu()
        event.accept()

    def show_click_menu(self):
        menu = QMenu()
        menu.setStyleSheet("""
            QMenu {
                background-color: rgba(255,255,255,0.95);
                border-radius: 12px;
                padding: 8px;
            }
            QMenu::item {
                padding: 8px 16px;
                border-radius: 8px;
                color: #333;
                font-size: 14px;
            }
            QMenu::item:selected { background-color:#72B9E6; color:white; }
        """)

        menu.addAction("😴 睡觉").triggered.connect(lambda: self.play_video("sleep"))
        menu.addAction("🚶 走路").triggered.connect(lambda: self.play_video("walk"))
        menu.addAction("🎾 玩耍").triggered.connect(lambda: self.play_video("play"))

        menu.exec(self.mapToGlobal(QPoint(30, -40)))

    # ===================== 右键菜单 =====================
    def contextMenuEvent(self, event):
        menu = QMenu()
        menu.setStyleSheet("""
            QMenu {
                background-color: rgba(255,255,255,0.95);
                border-radius: 12px;
                padding: 8px;
            }
            QMenu::item {
                padding: 8px 16px;
                border-radius: 8px;
                color: #333;
                font-size: 14px;
            }
            QMenu::item:selected { background-color:#72B9E6; color:white; }
        """)

        menu.addAction("▶ 开始专注").triggered.connect(self.start_pomodoro)
        menu.addAction("⏸ 暂停").triggered.connect(self.pause_pomodoro)
        menu.addAction("🔄 重置").triggered.connect(self.reset_pomodoro)
        menu.addAction("⚙️ 设置").triggered.connect(self.show_settings_dialog)
        menu.addSeparator()
        menu.addAction("😴 睡觉").triggered.connect(lambda: self.play_video("sleep"))
        menu.addAction("🚶 走路").triggered.connect(lambda: self.play_video("walk"))
        menu.addAction("🎾 玩耍").triggered.connect(lambda: self.play_video("play"))
        menu.addSeparator()
        menu.addAction("❌ 退出").triggered.connect(QApplication.quit)
        menu.exec(event.globalPos())

    # ===================== 番茄钟核心逻辑 =====================
    def init_pomodoro(self):
        self.pomo_timer = QTimer()
        self.pomo_timer.timeout.connect(self.update_pomo)
        self.remaining = self.config['focus'] * 60
        self.running = False
        self.is_focus = True

        self.time_label = QLabel(self)
        self.time_label.setStyleSheet("""
            color:white; background:rgba(0,0,0,0.4);
            padding:3px; border-radius:3px; font-size:12px;
        """)
        self.time_label.move(5,5)
        self.update_time_text()

    def update_pomo(self):
        if self.remaining > 0:
            self.remaining -= 1
            self.update_time_text()
        else:
            self.pomo_timer.stop()
            self.running = False
            # 弹出鼓励气泡
            self.pop_bubble_tip()

            if self.is_focus:
                # 专注结束 → 自动播放 break 休息视频
                self.play_video(self.BREAK_STATE)
                # 切换到休息倒计时
                self.remaining = self.config['break'] * 60
                self.is_focus = False
            else:
                # 休息结束 → 切回睡觉静止
                self.show_first_frame("sleep")
                # 切回专注倒计时
                self.remaining = self.config['focus'] * 60
                self.is_focus = True

            self.update_time_text()
            self.start_pomodoro()

    def update_time_text(self):
        m = self.remaining // 60
        s = self.remaining % 60
        self.time_label.setText(f"{m:02d}:{s:02d}")

    def start_pomodoro(self):
        if not self.running:
            self.pomo_timer.start(1000)
            self.running = True

    def pause_pomodoro(self):
        if self.running:
            self.pomo_timer.stop()
            self.running = False

    def reset_pomodoro(self):
        self.pomo_timer.stop()
        self.running = False
        self.is_focus = True
        self.remaining = self.config['focus'] * 60
        self.update_time_text()
        # 重置回到睡觉
        self.show_first_frame("sleep")

    # ===================== 设置弹窗 =====================
    def show_settings_dialog(self):
        d = QDialog(self)
        d.setWindowTitle("番茄钟设置")
        d.setFixedSize(260,140)
        layout = QVBoxLayout(d)

        f_layout = QHBoxLayout()
        f_layout.addWidget(QLabel("专注(分):"))
        f_spin = QSpinBox()
        f_spin.setRange(1,120)
        f_spin.setValue(self.config['focus'])
        f_layout.addWidget(f_spin)
        layout.addLayout(f_layout)

        b_layout = QHBoxLayout()
        b_layout.addWidget(QLabel("休息(分):"))
        b_spin = QSpinBox()
        b_spin.setRange(1,30)
        b_spin.setValue(self.config['break'])
        b_layout.addWidget(b_spin)
        layout.addLayout(b_layout)

        save = QPushButton("保存")
        save.clicked.connect(lambda: self.save(f_spin.value(),b_spin.value(),d))
        layout.addWidget(save)
        d.exec()

    def save(self,f,b,d):
        self.config['focus']=f
        self.config['break']=b
        self.save_config()
        self.reset_pomodoro()
        d.close()

    # ===================== 配置读写 =====================
    def load_config(self):
        path = os.path.expanduser("~/pet_config.json")
        default = {"focus":25,"break":5}
        if os.path.exists(path):
            try:
                with open(path,encoding='utf-8') as f:
                    cfg = json.load(f)
                    return {k:cfg[k] for k in default if k in cfg}
            except:
                pass
        return default

    def save_config(self):
        path = os.path.expanduser("~/pet_config.json")
        save_data = {"focus": self.config["focus"], "break": self.config["break"]}
        with open(path,'w',encoding='utf-8') as f:
            json.dump(save_data,f,indent=2)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    pet = PetWindow()
    pet.show()
    sys.exit(app.exec())