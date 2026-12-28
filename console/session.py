"""One conversation with the board over any byte link."""
import time

from . import games as gamefiles, packets, protocol as p
from .screen import Screen


class Transfer:
    TIMEOUT = 0.4

    def __init__(self, session, request, game, now):
        self.session, self.request, self.game = session, bytes([request]), game
        self.started = self.progress = now
        self.confirmed = self.next = self.resends = 0
        self.begin()

    def begin(self):
        self.session.send(p.P2B_LOAD_BEGIN, self.request + self.game.header)

    def ack(self, have, now):
        if self.confirmed < have <= len(self.game.code):
            self.confirmed, self.progress = have, now
            self.next = max(self.next, have)

    def poll(self, now):
        if now - self.progress > self.TIMEOUT:
            self.progress, self.next = now, self.confirmed
            self.resends += 1
            self.begin()
        while self.next < min(len(self.game.code), self.confirmed + p.GAME_WINDOW * p.GAME_CHUNK):
            number = self.next // p.GAME_CHUNK
            data = self.game.code[self.next:self.next + p.GAME_CHUNK]
            self.session.send(p.P2B_LOAD_DATA, self.request + number.to_bytes(2, "little") + data)
            self.next += len(data)


class Session:
    HELLO_INTERVAL = 0.5
    KEYS_INTERVAL = 0.25
    NUDGE_INTERVAL = 0.008
    REFRESH_INTERVAL = 0.5

    LIST_INTERVAL = 2.0

    def __init__(self, link, clock=time.perf_counter, games=()):
        self.link, self.clock, self.games = link, clock, list(games)
        self.state = self.transfer = None
        self.loads = []
        self.load_error = None
        self.decoder, self.screen = packets.Decoder(), Screen()
        self.sequence = self.keys = self.received = self.frames = self.tiles = self.refreshes = 0
        self.hello = self.frame = self.frame_keys = self.board_crc = self.error = None
        self.logs = []
        self.queue = b""
        self.next_hello = self.next_keys = self.next_refresh = self.next_nudge = self.next_list = 0.0
        self.need_refresh = False
        self.known_errors = 0

    def send(self, kind, payload=b""):
        self.queue += packets.encode(kind, self.sequence, payload)
        self.sequence += 1

    def set_keys(self, keys):
        if keys != self.keys:
            self.keys = keys
            self.next_keys = 0.0

    def check(self):
        self.board_crc = None
        self.send(p.P2B_CHECK)

    def poll(self):
        now = self.clock()
        if self.hello is None:
            if now >= self.next_hello:
                self.queue = b"\0"
                self.send(p.P2B_HELLO, bytes([p.PROTOCOL_VERSION]))
                self.next_hello = now + self.HELLO_INTERVAL
        elif now >= self.next_keys:
            self.send(p.P2B_KEYS, bytes([self.keys]))
            self.next_keys = now + self.KEYS_INTERVAL
        if self.hello is not None and self.state in (None, p.STATE_MENU) and now >= self.next_list:
            self.send(p.P2B_GAME_LIST, gamefiles.names(self.games))
            self.next_list = now + self.LIST_INTERVAL
        if self.transfer:
            self.transfer.poll(now)
        if not self.queue and now >= self.next_nudge:
            self.queue = b"\0"
        if self.queue:
            self.next_nudge = now + self.NUDGE_INTERVAL
            self.queue = self.queue[self.link.write(self.queue):]
        data = self.link.read()
        self.received += len(data)
        got = self.decoder.feed(data) if data else []
        for kind, payload in got:
            self.handle(kind, payload)
        errors = self.decoder.bad + self.decoder.lost - self.decoder.before_hello
        if self.hello is not None and errors != self.known_errors:
            self.need_refresh = True
        self.known_errors = errors
        if self.need_refresh and now >= self.next_refresh:
            self.send(p.P2B_REFRESH)
            self.refreshes += 1
            self.need_refresh, self.next_refresh = False, now + self.REFRESH_INTERVAL
        return got

    LENGTHS = {p.B2P_HELLO: 4, p.B2P_FRAME_END: 4, p.B2P_SCREEN_CRC: 2, p.B2P_LOAD_REQUEST: 2, p.B2P_ACK: 5, p.B2P_NAK: 2}

    def handle(self, kind, payload):
        if len(payload) != self.LENGTHS.get(kind, len(payload)):
            self.need_refresh = self.hello is not None
            return
        if kind == p.B2P_HELLO:
            if payload[0] != p.PROTOCOL_VERSION or tuple(payload[1:3]) != (p.SCREEN_W, p.SCREEN_H):
                self.error = f"the board speaks protocol {payload[0]}, this program {p.PROTOCOL_VERSION}"
            self.hello = payload
            self.state = self.transfer = None
            self.next_list = 0.0
        elif self.hello is None:
            return
        elif kind == p.B2P_TILES:
            try:
                self.tiles += self.screen.apply(payload)
            except ValueError:
                self.need_refresh = True
        elif kind == p.B2P_FRAME_END:
            self.frame, self.frame_keys = int.from_bytes(payload[:2], "little"), payload[2]
            self.frames += 1
            self.state = payload[3]
            if self.transfer and self.state != p.STATE_LOADING:
                if self.state == p.STATE_GAME:
                    self.loads.append((self.transfer.game.name, self.clock() - self.transfer.started, self.transfer.resends))
                self.transfer = None
        elif kind == p.B2P_LOAD_REQUEST:
            request, index = payload
            if index < len(self.games):
                if self.transfer and self.transfer.request[0] == request:
                    self.transfer.begin()
                else:
                    self.transfer = Transfer(self, request, self.games[index], self.clock())
        elif kind == p.B2P_ACK:
            if self.transfer and payload[0] == self.transfer.request[0]:
                self.transfer.ack(int.from_bytes(payload[1:5], "little"), self.clock())
        elif kind == p.B2P_NAK:
            if self.transfer and payload[0] == self.transfer.request[0]:
                self.load_error, self.transfer = payload[1], None
        elif kind == p.B2P_LOG:
            self.logs.append(payload.decode("ascii", "replace"))
        elif kind == p.B2P_SCREEN_CRC:
            self.board_crc = int.from_bytes(payload, "little")
