"""CI-only HTTPS CONNECT allow-list; logs destinations and byte counts, not content."""
import socket, socketserver, select, time, json, sys
ALLOWED = {'mirrors.tuna.tsinghua.edu.cn:443', 'mirrors.ustc.edu.cn:443'}
class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(30)
        remote = None
        sent = received = 0
        dest = ''
        result = 'rejected'
        try:
            line = self.rfile.readline(4097).decode('ascii').strip().split()
            if len(line) != 3 or line[0] != 'CONNECT':
                self.connection.sendall(b'HTTP/1.1 405 Method Not Allowed\r\n\r\n'); return
            dest = line[1].lower()
            for _ in range(64):
                h = self.rfile.readline(8193)
                if h == b'\r\n': break
                if not h or len(h)>8192: return
            else: return
            if dest not in ALLOWED:
                self.connection.sendall(b'HTTP/1.1 403 Forbidden\r\n\r\n'); return
            remote = socket.create_connection((dest[:-4],443),timeout=20)
            self.connection.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            result = 'connected'
            while True:
                ready,_,_=select.select([self.connection,remote],[],[],120)
                if not ready: break
                for src in ready:
                    data=src.recv(65536)
                    if not data: return
                    if src is remote:
                        self.connection.sendall(data); received+=len(data)
                    else:
                        remote.sendall(data); sent+=len(data)
        except (OSError, UnicodeError): pass
        finally:
            if remote: remote.close()
            print(json.dumps(dict(time=time.time(),destination=dest,result=result,up=sent,down=received)),flush=True)
class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
if __name__=='__main__':
    with Server(('127.0.0.1',3128), Handler) as server:
        print('MIRROR_PROXY_READY',flush=True);server.serve_forever()
