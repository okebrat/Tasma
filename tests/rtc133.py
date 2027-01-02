"""For 1.33 and later, run in the disposable Linux network used by rtc255.py."""
import base64
import unittest

import rtc255

# Both parts should match DATA. Only the first one arrives intact.
SUMS = base64.b64encode(base64.b64decode(rtc255.SUM) * 2).decode()


class Transfer(rtc255.Pair):
    def name(self, n):
        return f"{self.track}/{self.first + n:05d}.ts"

    def start_peer(self, page):
        # "open" is local. Wait for the other peer's inventory before asking
        # for a piece, instead of assuming delivery within a fixed delay.
        page.evaluate("""()=>{
          window.inventory = new Set();
          window.seenLists = [];
          function watch(channel) {
            channel.addEventListener("message", e=>{
              if (typeof e.data !== "string") return;
              const item = JSON.parse(e.data);
              if (item.h) seenLists.push(item.h.length);
              (item.h || []).forEach(k=>inventory.add(k));
              if (item.a) inventory.add(item.a);
              if (item.d) inventory.delete(item.d);
            });
            return channel;
          }
          const Native=window.RTCPeerConnection;
          window.RTCPeerConnection=class extends Native {
            constructor(opts) {
              super(opts);
              this.addEventListener("datachannel", e=>watch(e.channel));
            }
            createDataChannel(...args) { return watch(super.createDataChannel(...args)); }
          };
        }""")
        super().start_peer(page)

    def seed(self, a):
        a.evaluate("""([one, two, live])=>{
          const good = Uint8Array.from({length:65792}, (_,i)=>i%256);
          const damaged = good.slice(); damaged[0] = 1;
          if (!live) {
            peer.keep('v720/00000.ts',new ArrayBuffer(32));
            peer.keep('v720/00001.ts',new ArrayBuffer(32));
          }
          peer.keep(one,good.buffer);
          peer.keep(two,damaged.buffer);
        }""", [self.name(0), self.name(1), self.live])

    def check_transfer(self, a, b):
        keys = [self.name(0), self.name(1)]
        try:
            b.wait_for_function("keys=>keys.every(k=>inventory.has(k))",
                                arg=keys,
                                timeout=6000, polling=50)
        finally:
            # Counts only. Do not log candidate addresses, identities or messages.
            state = """async ()=>{
              const counts = [];
              (await rtc.getStats()).forEach(s=>{
                if (s.type==='data-channel') counts.push([s.messagesSent,s.messagesReceived]);
              });
              return [rtc.localDescription?.type,peer.state().links,peer.state().pieces,
                      seenLists,inventory.size,counts];
            }"""
            print("inventory", a.evaluate(state), b.evaluate(state), flush=True)
        ok = b.evaluate("""async k=>{
          try {
            const data=new Uint8Array(await peer.take(k).data);
            return data.length===65792 && data.every((v,i)=>v===i%256);
          } catch { return false; }
        }""", keys[0])
        self.assertTrue(ok, (a.evaluate("peer.state().gave"), b.evaluate("sumRequests")))
        self.assertEqual(b.evaluate("peer.state().got"), len(rtc255.DATA))
        self.assertEqual(a.evaluate("peer.state().gave"), len(rtc255.DATA))
        self.assertTrue(b.evaluate("""async k=>{
          try { await peer.take(k).data; return false; } catch { return true; }
        }""", keys[1]))
        # Prove that the bytes reached the channel and validation rejected them.
        self.assertEqual(a.evaluate("peer.state().gave"), len(rtc255.DATA) * 2)
        self.assertEqual(b.evaluate("peer.state().got"), len(rtc255.DATA))
        self.assertEqual(b.evaluate("peer.state().links"), 0)
        self.assertEqual(b.evaluate("sumRequests"), [
            ["/play/sums/" + self.room + "/" + self.track,
             str(self.first - 20) if self.live else None]])


class Live(Transfer):
    room = "localair01.L3"
    live = True
    first = 900000123
    level = track = "v0"
    checksums = str(first) + ":" + SUMS


class Audio(Transfer):
    room = "localvod01.1-example"
    track = "a1"
    checksums = SUMS


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(loader.loadTestsFromTestCase(cls) for cls in (Live, Audio))


if __name__ == "__main__":
    unittest.main(verbosity=2)
