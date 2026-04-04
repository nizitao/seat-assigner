import sys
import time
import pyautogui as g
import pyperclip
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                           QHBoxLayout, QLabel, QPushButton, QGroupBox, 
                           QRadioButton, QButtonGroup, QSpinBox, QStatusBar)
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QColor, QPalette

class SendWorker(QThread):
    """后台工作线程，避免界面卡顿"""
    finished = pyqtSignal()
    progress = pyqtSignal(str)
    
    def __init__(self, send_count, prepare_time, send_mode):
        super().__init__()
        self.send_count = send_count
        self.prepare_time = prepare_time
        self.send_mode = send_mode
        
    def run(self):
        # 倒计时准备
        for i in range(self.prepare_time, 0, -1):
            self.progress.emit(f"准备中... 请在 {i} 秒内点击目标窗口")
            time.sleep(1)
            
        # 执行发送
        self.progress.emit(f"开始发送 {self.send_count} 条消息...")
        for i in range(1, self.send_count + 1):
            # 粘贴操作
            if self.send_mode == 3:  # Mac系统
                g.hotkey('command', 'v')
            else:  # Windows
                g.hotkey('ctrl', 'v')
                
            # 发送操作
            if self.send_mode == 2:  # Ctrl+Enter
                g.hotkey('ctrl', 'enter')
            elif self.send_mode == 4:  # QQ/微信
                g.press('enter')
                time.sleep(0.1)  # QQ/微信需要额外延迟
            else:  # 普通Enter
                g.press('enter')
                
            self.progress.emit(f"已发送: {i}/{self.send_count}")
            time.sleep(0.05)  # 小延迟，防止过快
            
        self.progress.emit("✅ 发送完成!")
        self.finished.emit()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('✨ 连续发送器(怼人神器) ✨')
        self.setGeometry(100, 100, 650, 500)
        
        # 设置全局样式
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f7fa;
            }
            QLabel {
                font-family: "Microsoft YaHei", "SimSun", sans-serif;
                font-size: 14px;
                color: #2c3e50;
            }
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 10px;
                border-radius: 5px;
                font-family: "Microsoft YaHei", sans-serif;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:pressed {
                background-color: #2573a7;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
                color: #7f8c8d;
            }
            QSpinBox {
                padding: 5px;
                border: 2px solid #3498db;
                border-radius: 4px;
                font-size: 16px;
                width: 80px;
            }
            QGroupBox {
                border: 2px solid #3498db;
                border-radius: 8px;
                margin-top: 1ex;
                font-weight: bold;
                color: #2980b9;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                background-color: #e3f2fd;
                border-radius: 3px;
            }
            QRadioButton {
                font-size: 14px;
                padding: 5px;
            }
            QRadioButton::indicator {
                width: 16px;
                height: 16px;
            }
            QStatusBar {
                background-color: #ecf0f1;
                color: #7f8c8d;
                font-size: 12px;
            }
        """)
        
        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(30, 20, 30, 20)
        main_layout.setSpacing(20)
        
        # 标题
        title_label = QLabel('💥 连续发送器 (怼人神器) 💥')
        title_label.setStyleSheet("""
            font-size: 28px;
            font-weight: bold;
            color: #e74c3c;
            text-align: center;
            margin: 10px 0;
        """)
        title_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title_label)
        
        # 内容提示卡片
        content_card = QGroupBox('📋 剪贴板内容')
        content_card.setStyleSheet("""
            QGroupBox {
                border: 2px solid #2ecc71;
                border-radius: 8px;
                margin-top: 20px;
                font-weight: bold;
                color: #27ae60;
            }
        """)
        content_layout = QVBoxLayout()
        self.clipboard_preview = QLabel('正在获取剪贴板内容...')
        self.clipboard_preview.setStyleSheet("""
            font-size: 16px;
            color: #2c3e50;
            background-color: #ffffff;
            padding: 15px;
            border-radius: 5px;
            border: 1px solid #ecf0f1;
            min-height: 60px;
        """)
        self.clipboard_preview.setWordWrap(True)
        content_layout.addWidget(self.clipboard_preview)
        content_card.setLayout(content_layout)
        main_layout.addWidget(content_card)
        
        # 参数设置
        params_layout = QHBoxLayout()
        
        # 准备时间
        prepare_layout = QVBoxLayout()
        prepare_label = QLabel('⏱️ 准备时间(秒)')
        prepare_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.prepare_time_spin = QSpinBox()
        self.prepare_time_spin.setRange(3, 60)
        self.prepare_time_spin.setValue(5)
        self.prepare_time_spin.setStyleSheet("font-size: 18px;")
        prepare_layout.addWidget(prepare_label)
        prepare_layout.addWidget(self.prepare_time_spin)
        params_layout.addLayout(prepare_layout)
        
        # 发送次数
        count_layout = QVBoxLayout()
        count_label = QLabel('📨 发送次数')
        count_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        self.send_count_spin = QSpinBox()
        self.send_count_spin.setRange(1, 500)
        self.send_count_spin.setValue(20)
        self.send_count_spin.setStyleSheet("font-size: 18px;")
        count_layout.addWidget(count_label)
        count_layout.addWidget(self.send_count_spin)
        params_layout.addLayout(count_layout)
        
        main_layout.addLayout(params_layout)
        
        # 发送方式
        mode_group = QGroupBox('⚙️ 发送方式选择')
        mode_layout = QVBoxLayout()
        mode_layout.setSpacing(10)
        
        # 按钮组
        self.mode_group = QButtonGroup()
        
        modes = [
            ('⏎ 普通Enter', 1),
            ('⌃ Ctrl+Enter', 2),
            ('⌘ Mac系统', 3),
            ('💬 QQ/微信', 4)
        ]
        
        for text, value in modes:
            radio = QRadioButton(text)
            radio.setStyleSheet("font-size: 16px;")
            if value == 1:
                radio.setChecked(True)
            self.mode_group.addButton(radio, value)
            mode_layout.addWidget(radio)
        
        mode_group.setLayout(mode_layout)
        main_layout.addWidget(mode_group)
        
        # 状态显示
        self.status_label = QLabel('⏳ 准备就绪，点击下方按钮开始')
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("""
            font-size: 18px;
            font-weight: bold;
            color: #3498db;
            padding: 15px;
            background-color: #e3f2fd;
            border-radius: 8px;
            margin: 10px 0;
        """)
        main_layout.addWidget(self.status_label)
        
        # 发送按钮
        self.send_btn = QPushButton('🚀 开始发送 (点击后迅速切换到目标窗口)')
        self.send_btn.setMinimumHeight(60)
        self.send_btn.clicked.connect(self.start_sending)
        main_layout.addWidget(self.send_btn)
        
        # 状态栏
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage("就绪 • 请先复制要发送的内容到剪贴板")
        
        # 定时器用于更新剪贴板预览
        self.clipboard_timer = QTimer()
        self.clipboard_timer.timeout.connect(self.update_clipboard_preview)
        self.clipboard_timer.start(2000)  # 每2秒更新一次
        
        # 初始更新剪贴板
        self.update_clipboard_preview()
        
        # 工作线程
        self.worker = None
        
    def update_clipboard_preview(self):
        """更新剪贴板内容预览"""
        try:
            text = pyperclip.paste()
            if not text or text.strip() == "":
                self.clipboard_preview.setText("剪贴板为空，请先复制要发送的内容")
                self.clipboard_preview.setStyleSheet("""
                    font-size: 16px;
                    color: #e74c3c;
                    background-color: #fef6f6;
                    padding: 15px;
                    border-radius: 5px;
                    border: 1px solid #f8d7da;
                    min-height: 60px;
                """)
                return
                
            # 截取前100个字符作为预览
            preview = text[:100] + "..." if len(text) > 100 else text
            self.clipboard_preview.setText(preview)
            self.statusBar.showMessage(f"已就绪 • 剪贴板内容长度: {len(text)} 字符")
        except Exception as e:
            self.clipboard_preview.setText(f"获取剪贴板内容时出错: {str(e)}")
            self.clipboard_preview.setStyleSheet("""
                color: #e74c3c;
                background-color: #fef6f6;
                padding: 15px;
                border-radius: 5px;
            """)
    
    def start_sending(self):
        """开始发送过程"""
        # 获取参数
        send_count = self.send_count_spin.value()
        prepare_time = self.prepare_time_spin.value()
        send_mode = self.mode_group.checkedId()
        
        if send_mode == -1:  # 如果没有选中任何选项
            send_mode = 1
        
        # 禁用按钮
        self.send_btn.setEnabled(False)
        self.send_btn.setText('🕒 任务进行中，请等待...')
        
        # 创建并启动工作线程
        self.worker = SendWorker(send_count, prepare_time, send_mode)
        self.worker.progress.connect(self.update_status)
        self.worker.finished.connect(self.sending_finished)
        self.worker.start()
    
    def update_status(self, message):
        """更新状态显示"""
        self.status_label.setText(message)
        if "准备中" in message:
            self.status_label.setStyleSheet("""
                font-size: 18px;
                font-weight: bold;
                color: #e67e22;
                padding: 15px;
                background-color: #fef9e7;
                border-radius: 8px;
                margin: 10px 0;
            """)
        elif "发送完成" in message:
            self.status_label.setStyleSheet("""
                font-size: 18px;
                font-weight: bold;
                color: #27ae60;
                padding: 15px;
                background-color: #ebf5eb;
                border-radius: 8px;
                margin: 10px 0;
            """)
        elif "已发送" in message:
            self.status_label.setStyleSheet("""
                font-size: 18px;
                font-weight: bold;
                color: #3498db;
                padding: 15px;
                background-color: #e3f2fd;
                border-radius: 8px;
                margin: 10px 0;
            """)
    
    def sending_finished(self):
        """发送完成"""
        # 恢复按钮
        self.send_btn.setEnabled(True)
        self.send_btn.setText('💫 再次发送 (点击后迅速切换到目标窗口)')
        
        # 3秒后恢复状态提示
        QTimer.singleShot(3000, lambda: self.update_status("⏳ 准备就绪，点击下方按钮开始"))

if __name__ == '__main__':
    app = QApplication(sys.argv)
    
    # 设置应用字体
    app_font = QFont("Microsoft YaHei", 10)
    app.setFont(app_font)
    
    # 创建并显示主窗口
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec_())
