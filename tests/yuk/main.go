// Vaqtinchalik yuk sinovi: N ta tomoshabin, har biri o'z TLS ulanishi bilan, p2p.js qoidasi bo'yicha so'raydi.
// yuk URL N SONIYA KIRISH  (KIRISH: shuncha soniyada hammasi kirib bo'ladi)   |   yuk URL max SONIYA ULANISH
package main
import ("bytes";"context";"crypto/tls";"encoding/json";"fmt";"io";"math/rand";"net";"net/http";"os";"sort";"strconv";"strings";"sync";"sync/atomic";"time")
var ok, bad, refused, met, mails, conns int64
var mu sync.Mutex; var lat []float64; var codes = map[string]int{}
var start = time.Now()
var one *http.Client
func client(i int) *http.Client { if os.Getenv("UNIX") != "" { mu.Lock(); defer mu.Unlock(); if one == nil { one = client_(i); one.Transport.(*http.Transport).MaxIdleConnsPerHost = 64; one.Transport.(*http.Transport).MaxConnsPerHost, _ = strconv.Atoi(os.Getenv("CONNS")) }; return one }; return client_(i) }
func client_(i int) *http.Client {
 ips := strings.Split(os.Getenv("SRC"), ",")
 d := &net.Dialer{Timeout: 20*time.Second}
 if ips[0] != "" { d.LocalAddr = &net.TCPAddr{IP: net.ParseIP(ips[i%len(ips)])} }
 dial := d.DialContext
 if x := os.Getenv("UNIX"); x != "" { dial = func(c context.Context, _, _ string) (net.Conn, error) { return d.DialContext(c, "unix", x) }; d.LocalAddr = nil }
 return &http.Client{Timeout: 30*time.Second, Transport: &http.Transport{DialContext: dial, TLSClientConfig: &tls.Config{InsecureSkipVerify: true, ClientSessionCache: tls.NewLRUClientSessionCache(1)}, MaxIdleConnsPerHost: 1, IdleConnTimeout: 300*time.Second, ReadBufferSize: 2048, WriteBufferSize: 2048,
  ProxyConnectHeader: nil}}
}
type ans struct{ Mail [][2]string; Peers []string; Next, Wait float64 }
func post(c *http.Client, url string, body []byte) (*ans, error) {
 t := time.Now(); r, e := c.Post(url, "text/plain", bytes.NewReader(body))
 if os.Getenv("OLD") != "" { }
 if e != nil { atomic.AddInt64(&bad,1); mu.Lock(); s:=e.Error(); if len(s)>60 {s=s[len(s)-60:]}; codes[s]++; mu.Unlock(); return nil, e }
 b, _ := io.ReadAll(r.Body); r.Body.Close()
 if r.StatusCode != 200 { atomic.AddInt64(&bad,1); mu.Lock(); codes[r.Status]++; mu.Unlock(); return nil, fmt.Errorf("%d", r.StatusCode) }
 ms := time.Since(t).Seconds()*1000; atomic.AddInt64(&ok,1); mu.Lock(); lat = append(lat, ms); mu.Unlock()
 a := &ans{}; json.Unmarshal(b, a); return a, nil
}
var sdp = strings.Repeat("a=candidate:1 1 udp 2113937151 203.0.113.9 5000 typ srflx raddr 0.0.0.0 rport 0 ", 18)
func viewer(i int, url string, wait time.Duration) {
 r := rand.New(rand.NewSource(int64(i))); id := fmt.Sprintf("%016x", r.Uint64()); secret := fmt.Sprintf("%032x", r.Uint64())
 time.Sleep(wait); c := client(i); begin := time.Now(); base := r.Intn(900); links := map[string]time.Time{}; on := map[string]bool{}; var box [][2]string
 give := i%2 == 0; var due time.Time
 for {
  now := time.Now(); for k, t := range links { if !on[k] && now.After(t) { delete(links, k) } }
  last := base + int(now.Sub(begin).Seconds()/6); free, ll := 0, last; if give { free = 8-len(links); if free<0 {free=0} } else { ll = 0 }
  known := []string{}; mine := 0; for k := range links { known = append(known, k); mine++ }
  want := 4-mine; if want < 0 { want = 0 }
  n := len(box); if n > 8 { n = 8 }; send := box[:n]; box = box[n:]; if send == nil { send = [][2]string{} }
  b, _ := json.Marshal(map[string]any{"id": id, "secret": secret, "level": "v720", "at": last+1, "first": max(0,last-30), "last": ll, "free": free, "links": len(on), "known": known, "want": want, "send": send, "peers": 4000000, "servers": 4000000})
  a, e := post(c, url, b)
  if e != nil { time.Sleep(time.Duration(20+r.Intn(20))*time.Second); continue }
  if a.Next > 55 { atomic.AddInt64(&refused,1) }
  for _, m := range a.Mail { atomic.AddInt64(&mails,1)
   if strings.HasPrefix(m[1], `{"o"`) && give && len(links) < 8 { links[m[0]] = now.Add(time.Hour); on[m[0]] = true; box = append(box, [2]string{m[0], `{"r":"`+sdp+`"}`}) } else if strings.HasPrefix(m[1], `{"r"`) { if _, x := links[m[0]]; x { on[m[0]] = true; links[m[0]] = now.Add(time.Hour); atomic.AddInt64(&met,1) } } }
  for _, p := range a.Peers { if _, x := links[p]; !x && len(links) < 8 { links[p] = now.Add(time.Duration(a.Wait+20)*time.Second); box = append(box, [2]string{p, `{"o":"`+sdp+`"}`}); due = now.Add(time.Duration(a.Wait*1000)*time.Millisecond) } }
  waiting := false; for k := range links { if !on[k] { waiting = true } }
  s := a.Next; if len(box) > 0 { s = 1.5 } else if waiting { l := time.Until(due).Seconds(); if l <= 0 { l = 4 }; if l < s { s = l } }
  time.Sleep(time.Duration(s*1000)*time.Millisecond)
 }
}
func report(tag string, secs float64) {
 mu.Lock(); l := lat; lat = nil; cs := fmt.Sprint(codes); codes = map[string]int{}; mu.Unlock(); sort.Float64s(l)
 q := func(p float64) float64 { if len(l)==0 {return 0}; return l[int(float64(len(l)-1)*p)] }
 fmt.Printf("NATIJA %s: %.0f so'rov/s, kechikish p50 %.0f ms, p99 %.0f ms, xato %d %s, sig'magan %d, ulangan %d, xat %d\n", tag, float64(len(l))/secs, q(.5), q(.99), atomic.SwapInt64(&bad,0), cs, atomic.SwapInt64(&refused,0), atomic.LoadInt64(&met), atomic.LoadInt64(&mails))
}
func main() {
 url := os.Args[1]; secs, _ := strconv.Atoi(os.Args[3]); in, _ := strconv.Atoi(os.Args[4])
 if os.Args[2] == "max" {
  for w := 0; w < in; w++ { go func(w int) { c := client(w); r := rand.New(rand.NewSource(int64(w)+time.Now().UnixNano())); n,_ := strconv.Atoi(os.Getenv("N"))
   for { i := r.Intn(n); a := r.Intn(900)+10; b := fmt.Sprintf(`{"id":"%016x","secret":"%032x","level":"v720","at":%d,"first":0,"last":%d,"free":%d,"links":3,"known":["%016x","%016x","%016x"],"want":%d,"send":[],"peers":4000000,"servers":4000000}`, i, i, a+1, a, (i%2)*6, r.Int63(), r.Int63(), r.Int63(), r.Intn(2)); post(c, url, []byte(b)) } }(w) }
  time.Sleep(3*time.Second); mu.Lock(); lat = nil; mu.Unlock(); time.Sleep(time.Duration(secs)*time.Second); report("eng ko'pi", float64(secs)); return }
 n, _ := strconv.Atoi(os.Args[2])
 for i := 0; i < n; i++ { go viewer(i, url, time.Duration(float64(in)*float64(i)/float64(n)*1000)*time.Millisecond) }
 time.Sleep(time.Duration(in)*time.Second); report(fmt.Sprintf("%d kirayotganda", n), float64(in))
 for k := 0; k < secs/20; k++ { time.Sleep(20*time.Second); report(fmt.Sprintf("%d turg'un", n), 20) }
}
