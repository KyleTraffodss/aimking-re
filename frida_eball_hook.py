import frida, time, sys

# Hook I1IiI1l/lI1I1I1.LiLl1LILl (get) and OOO00oo00oO (set) to see what
# eball_nativedata looks like at runtime (before/after native processing).
# Requires gadget5 build (Frida listening on 127.0.0.1:27042).

d = frida.get_device_manager().add_remote_device('127.0.0.1:27042')
s = d.attach('Gadget')

src = r"""
Java.perform(function () {
    var C = Java.use('I1IiI1l.lI1I1I1');
    C.LiLl1LILl.overload('java.lang.String', 'java.lang.String').implementation = function (k, def) {
        var r = this.LiLl1LILl(k, def);
        send({op: 'get', key: k, def: def, ret: r});
        return r;
    };
    C.OOO00oo00oO.overload('java.lang.String', 'java.lang.String').implementation = function (k, v) {
        send({op: 'set', key: k, val: v});
        this.OOO00oo00oO(k, v);
    };
    send({hooked: true});
});
"""

sc = s.create_script(src)
def on_msg(m, data):
    if m.get('type') == 'send':
        p = m['payload']
        if p.get('hooked'):
            print('hooked', flush=True)
        else:
            print(p, flush=True)
    else:
        print('ERR', m, flush=True)
sc.on('message', on_msg)
sc.load()
print('waiting 60s...', flush=True)
time.sleep(60)
