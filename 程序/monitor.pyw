import sys,ctypes,pathlib,traceback
sys.dont_write_bytecode=True
from PySide6.QtWidgets import QApplication
from PySide6.QtNetwork import QLocalServer,QLocalSocket
from PySide6.QtCore import QCoreApplication
from monitor_ui import Monitor

def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LocalTools.CodexMonitor.3')
    app=QApplication(sys.argv)
    app.setApplicationName('Codex 监控')
    server=QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    key='LocalCodexMonitorDesktop3'
    existing=QLocalSocket()
    existing.connectToServer(key)
    if existing.waitForConnected(400):
        existing.disconnectFromServer()
        return 0
    if not server.listen(key):return 1
    window=Monitor()
    def activate():
        sock=server.nextPendingConnection()
        if sock:sock.deleteLater()
        window.reveal()
    server.newConnection.connect(activate)
    window.show()
    app.lastWindowClosed.connect(app.quit)
    return app.exec()
if __name__=='__main__':
    try:sys.exit(main())
    except Exception:
        (pathlib.Path(__file__).parent/'startup-error.log').write_text(traceback.format_exc(),encoding='utf8')
        raise
