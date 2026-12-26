"""The small programs that run on the graphics chip; scene.py uses them."""

SOLID_VS = """
#version 330
uniform mat4 u_model; uniform mat4 u_vp; uniform mat4 u_light;
in vec3 in_pos; in vec3 in_normal; in vec4 in_seen;
centroid out vec3 v_pos; centroid out vec3 v_local; centroid out vec4 v_light; centroid out vec3 v_normal; centroid out vec4 v_seen;
void main(){
  vec4 w = u_model * vec4(in_pos, 1.0);
  v_pos = w.xyz; v_local = in_pos; v_normal = in_normal; v_seen = in_seen;
  v_light = u_light * w;
  gl_Position = u_vp * w;
}
"""

# A thing looks real by what mirrors in it, by the dark in its gaps, and by its small faults.
# So: the photo studio of tools/build_studio.py, sharp or soft depending on the material; how
# much of the room each point can see; and seams, grain and grip that the triangles are too
# large for. u_kind says which of those a part has: see KINDS in scene.py.
SOLID_FS = """
#version 330
uniform mat4 u_model; uniform vec3 u_eye; uniform vec3 u_key; uniform int u_kind;
uniform vec3 u_base; uniform float u_rough; uniform float u_coat; uniform float u_metal;
uniform vec3 u_glow; uniform float u_glow_amount; uniform vec4 u_arms; uniform vec3 u_bar;
uniform sampler2DShadow u_shadow; uniform sampler3D u_studio; uniform sampler2D u_grain; uniform vec3 u_matt[9];
uniform sampler2D u_decal; uniform vec4 u_decal_box; uniform vec4 u_decal_uv; uniform vec3 u_decal_ink;
uniform int u_spots; uniform vec4 u_spot_pos[20]; uniform vec3 u_spot_color[20];
centroid in vec3 v_pos; centroid in vec3 v_local; centroid in vec4 v_light; centroid in vec3 v_normal; centroid in vec4 v_seen;
out vec4 f_color;
const int SHELL = 1, GEM = 2, CAP = 3, ARROWS = 4;

vec3 mirrored(vec3 d, float rough){   // the sphere is folded into a square there, and each layer is rougher
  vec2 p = d.xy / (abs(d.x) + abs(d.y) + abs(d.z));
  if (d.z < 0.0) p = (1.0 - abs(p.yx)) * vec2(p.x < 0.0 ? -1.0 : 1.0, p.y < 0.0 ? -1.0 : 1.0);
  float l = rough < 0.25 ? rough * 8.0 : rough < 0.42 ? 2.0 + (rough - 0.25) * 5.88 : rough < 0.65 ? 3.0 + (rough - 0.42) * 4.35 : 4.0 + (rough - 0.65) * 2.86;
  return texture(u_studio, vec3((p * 63.0 + 64.0) / 128.0, (l + 0.5) / 6.0)).rgb;
}
vec3 matt(vec3 n){
  return max(u_matt[0] * 0.282095 + (u_matt[1] * n.y + u_matt[2] * n.z + u_matt[3] * n.x) * 0.488603
           + (u_matt[4] * n.x * n.y + u_matt[5] * n.y * n.z + u_matt[7] * n.x * n.z) * 1.092548
           + u_matt[6] * 0.315392 * (3.0 * n.z * n.z - 1.0) + u_matt[8] * 0.546274 * (n.x * n.x - n.y * n.y), vec3(0.0));
}
float lit(){
  vec3 p = v_light.xyz / v_light.w * 0.5 + 0.5;
  p.z -= 0.0022;
  float s = 0.0, turn = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) * 6.2831853;
  vec2 a = vec2(cos(turn), sin(turn)) * 0.0038;
  for (int i = 0; i < 5; i++) {   // points on a spiral, turned differently in each pixel: a soft edge
    s += texture(u_shadow, vec3(p.xy + a * sqrt((float(i) + 0.5) * 0.2), p.z));
    a = mat2(-0.7373688, 0.6754903, -0.6754903, -0.7373688) * a;
  }
  return s * 0.2;
}
float box(vec2 p, vec2 b, float r){ vec2 q = abs(p) - b + r; return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r; }
float join(float a, float b, float k){ float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0); return mix(b, a, h) - k * h * (1.0 - h); }
float inner(vec2 p){   // the polished part around the sticks
  p.x = abs(p.x);
  float d = join(length(p - vec2(2.88, -1.32)) - 1.72, box(p - vec2(0.0, -0.95), vec2(2.5, 1.18), 0.4), 0.75);
  return join(d, box(p - vec2(0.0, -3.1), vec2(3.7, 1.6), 0.5), 0.6);
}
float panel(vec2 p){ return box(p - vec2(0.0, 1.80), vec2(1.90 + 0.09 * (p.y - 1.8), 1.17), 0.36); }
float grip(vec2 p){ return (p.y + 1.95 - 0.46 * (abs(p.x) - 5.0)) * 0.91; }
float half_(vec3 p){   // how far above the place where the front and the back of the controller meet; bend() in tools/build_models.py
  float middle = (1.0 - smoothstep(3.7, 5.4, abs(p.x))) * (1.0 - smoothstep(2.6, 4.4, -p.y));
  return p.z + 0.10 + 0.105 * pow(max(0.0, -0.2 - p.y), 1.5) * (1.0 - middle);
}
float shoulder(vec3 p){   // how far beside L1 and R1; the same as in tools/build_models.py
  p.x = abs(p.x) - 5.0;
  p.y += 0.09 * max(p.x, 0.0) * max(p.x, 0.0);
  vec3 q = abs(p - vec3(0.0, 4.05, 0.28)) - vec3(1.95, 0.82, 0.32);
  return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - 0.3;
}
float line(vec2 p, vec2 a, vec2 b){ vec2 q = p - a, w = b - a; return length(q - w * clamp(dot(q, w) / dot(w, w), 0.0, 1.0)); }

void main(){
  vec3 l = normalize(v_normal), base = u_base, shine = vec3(0.0);
  mat3 turn = mat3(u_model);
  vec3 v = normalize(u_eye - v_pos), look = v * turn;   // the same in the part's own space
  float rough = u_rough, coat = u_coat, metal = u_metal, open = v_seen.w, skin = 0.0;
  vec3 seen = normalize(v_seen.xyz);

  if (u_kind == SHELL) {
    vec2 p = v_local.xy;
    float face = smoothstep(0.15, 0.4, l.z), a = inner(p), b = panel(p), g = grip(p);
    float black = face * (1.0 - smoothstep(-0.012, 0.012, min(a, b)));
    float rubber = (1.0 - smoothstep(-0.012, 0.012, g)) * step(3.6, abs(p.x)) * (1.0 - black);
    skin = 0.13 * (1.0 - black) * (1.0 - rubber);
    base = mix(mix(base, vec3(0.0065), black), vec3(0.011), rubber);
    rough = mix(mix(rough, 0.16, black), 0.62, rubber); coat = mix(mix(coat, 0.0, black), 0.0, rubber);
    // Seams between the parts: a dark gap with an edge on both sides that catches light.
    bool other = abs(g) < min(abs(a), abs(b)) && abs(p.x) > 3.6 && a > 0.0;
    float d = other ? g : abs(a) < abs(b) ? a : b, wide = max(fwidth(d), 0.004), on = other ? 1.0 : face;
    if (abs(d) < 0.085) {
      vec2 e = vec2(0.02, 0.0);
      vec2 slope = other ? vec2(-0.42 * sign(p.x), 0.91)
                 : abs(a) < abs(b) ? vec2(inner(p + e.xy) - inner(p - e.xy), inner(p + e.yx) - inner(p - e.yx)) * 25.0
                                   : vec2(panel(p + e.xy) - panel(p - e.xy), panel(p + e.yx) - panel(p - e.yx)) * 25.0;
      float gap = on * (1.0 - smoothstep(0.016 - wide * 0.5, 0.016 + wide * 0.8, abs(d))) * min(1.0, 0.030 / wide);
      l = normalize(l - vec3(slope, 0.0) * sign(d) * on * 0.42 * smoothstep(0.075, 0.018, abs(d)));
      base *= 1.0 - 0.9 * gap; open *= 1.0 - 0.88 * gap;
    }
    if (v_local.y > 2.5) {   // a thin shadow around the shoulder buttons
      float s = shoulder(v_local), dark = smoothstep(0.075, 0.03, s);
      base *= 1.0 - 0.92 * dark; open *= 1.0 - 0.92 * dark;
    }
    float h = half_(v_local);
    if (abs(h) < 0.10) {
      float wide = max(fwidth(h), 0.004), gap = (1.0 - smoothstep(0.018 - wide * 0.5, 0.018 + wide * 0.8, abs(h))) * min(1.0, 0.034 / wide);
      l = normalize(l - vec3(0.0, 0.0, 0.5 * sign(h) * smoothstep(0.09, 0.02, abs(h))));
      base *= 1.0 - 0.9 * gap; open *= 1.0 - 0.9 * gap; rubber *= smoothstep(0.03, 0.10, abs(h));
    }
    if (rubber > 0.0) {   // small studs, as on the grips of good tools
      vec2 q = (abs(l.z) > 0.62 ? p : abs(l.x) > abs(l.y) ? v_local.yz : v_local.xz) / 0.150;
      q.x += 0.5 * mod(floor(q.y), 2.0);
      vec2 c = fract(q) - 0.5;
      float r = length(c) / 0.36, soft = clamp(1.25 - max(fwidth(q.x), fwidth(q.y)) * 2.2, 0.0, 1.0) * rubber * smoothstep(0.0, 0.10, -g);
      l = normalize(l + (abs(l.z) > 0.62 ? vec3(c, 0.0) : abs(l.x) > abs(l.y) ? vec3(0.0, c) : vec3(c.x, 0.0, c.y)) * 2.1 * step(r, 1.0) * r * soft);
      open *= 1.0 - 0.45 * smoothstep(0.75, 1.15, r) * soft;
    }
    // Two thin lights beside the panel.
    float bar = min(line(vec2(abs(p.x), p.y), vec2(2.055, 0.98), vec2(2.185, 2.62)), 9.0);
    shine += u_bar * face * (smoothstep(0.036, 0.022, bar) * 2.6 + exp(-bar * 7.5) * 0.10);
  } else if (u_kind == GEM) {   // clear resin over a coloured ground: what is printed lies below the surface
    vec2 q = v_local.xy - look.xy / max(look.z, 0.35) * 0.17 * smoothstep(0.1, 0.3, v_local.z);
    vec3 key = u_key * turn;
    float r = length(q) / 0.5, through = pow(clamp(dot(-normalize(key.xy + 1e-4), q) / 0.5 + 0.12, 0.0, 1.0), 1.6);
    base *= mix(0.16, 0.62, smoothstep(1.05, 0.2, r)) + 1.5 * through;
    if (u_decal_box.z > 0.0) {
      vec2 at = q / u_decal_box.zw * 0.5 + 0.5;
      if (all(greaterThan(at, vec2(0.0))) && all(lessThan(at, vec2(1.0))) && l.z > 0.4)
        base = mix(base, u_decal_ink, texture(u_decal, mix(u_decal_uv.xy, u_decal_uv.zw, at)).r);
    }
    base *= smoothstep(-0.12, 0.20, v_local.z);
  } else if (u_kind == CAP) {   // ridges on the rim, for the thumb
    float r = length(v_local.xy), around = atan(v_local.y, v_local.x) * 52.0;
    float on = smoothstep(0.715, 0.745, r) * step(1.32, v_local.z) * clamp(1.4 - fwidth(around) * 0.45, 0.0, 1.0);
    vec2 out_ = v_local.xy / max(r, 1e-3);
    l = normalize(l + vec3(-out_.y, out_.x, 0.0) * cos(around) * 0.75 * on);
    open *= 1.0 - 0.45 * on * (0.5 - 0.5 * sin(around));
    skin = 0.20;
  } else if (u_kind == ARROWS) {   // a small arrow pressed into each arm
    vec2 p = abs(v_local.x) > abs(v_local.y) ? vec2(v_local.y, abs(v_local.x)) : vec2(v_local.x, abs(v_local.y));
    float d = max(abs(p.x) * 0.80 + (p.y - 1.03) * 0.60, 0.80 - p.y), wide = max(fwidth(d), 0.004);
    float cut_ = (1.0 - smoothstep(-wide, wide, d)) * step(0.5, l.z);
    base = mix(base, vec3(0.10, 0.105, 0.12), cut_ * 0.8); rough = mix(rough, 0.5, cut_);
  }
  if (u_kind != GEM && u_decal_box.z > 0.0) {
    vec2 q = (v_local.xy - u_decal_box.xy) / u_decal_box.zw * 0.5 + 0.5;
    if (all(greaterThan(q, vec2(0.0))) && all(lessThan(q, vec2(1.0))) && l.z > 0.5) {
      float ink = texture(u_decal, mix(u_decal_uv.xy, u_decal_uv.zw, q)).r;
      base = mix(base, u_decal_ink, ink); rough = mix(rough, 0.28, ink); metal = mix(metal, 0.9, ink);
    }
  }
  if (skin > 0.0) {   // the grain of moulded plastic
    vec3 s = abs(l);
    vec2 at = s.z > max(s.x, s.y) ? v_local.xy : s.x > s.y ? v_local.yz : v_local.xz;
    vec2 lean = (texture(u_grain, at / 1.9).rg - 0.5) * skin;
    l = normalize(l + (s.z > max(s.x, s.y) ? vec3(lean, 0.0) : s.x > s.y ? vec3(0.0, lean) : vec3(lean.x, 0.0, lean.y)));
  }

  vec3 n = turn * l, ways = turn * seen, dx = dFdx(n), dy = dFdy(n);
  rough = min(1.0, sqrt(rough * rough + min(0.30 * (dot(dx, dx) + dot(dy, dy)), 0.20)));   // what bends within one pixel would only glitter
  float shade = lit(), ndv = clamp(dot(n, v), 0.02, 1.0);
  vec3 light = matt(normalize(n + ways * 0.6)) * open + vec3(1.0, 0.975, 0.94) * 1.85 * max(dot(n, u_key) * 0.90 + 0.10, 0.0) * shade * mix(0.35, 1.0, open);
  for (int i = 0; i < u_spots; i++) {   // light thrown by glowing buttons and by the chosen pane
    vec3 to = u_spot_pos[i].xyz - v_pos; float d2 = dot(to, to);
    light += u_spot_color[i] * u_spot_pos[i].w * (0.35 + 0.65 * max(dot(n, to / sqrt(d2 + 1e-4)), 0.0)) * open * 2.6 / (0.6 + d2 * 1.3);
  }
  // What mirrors in it, as far as nothing is in the way.
  vec3 back_ = reflect(-v, n), polished = reflect(-v, normalize(mix(n, turn * normalize(v_normal), 0.6)));
  float cone = sqrt(max(1.0 - open, 0.0)), free = smoothstep(-0.30 - rough * 0.4, 0.22, dot(ways, back_) - cone) * mix(0.35, 1.0, open);
  vec3 f0 = mix(vec3(0.042), base, metal);
  vec4 k = rough * vec4(-1.0, -0.0275, -0.572, 0.022) + vec4(1.0, 0.0425, 1.04, -0.04);
  float k2 = min(k.x * k.x, exp2(-9.28 * ndv)) * k.x + k.y;
  vec3 c = base * (1.0 - metal) * light + mirrored(back_, rough) * (f0 * (-1.04 * k2 + k.z) + 1.04 * k2 + k.w) * free;
  if (coat > 0.0) {
    float f = coat * (0.04 + 0.96 * pow(1.0 - clamp(dot(turn * normalize(v_normal), v), 0.0, 1.0), 5.0));
    c = c * (1.0 - f) + mirrored(polished, 0.05) * f * free;
  }

  float g = u_glow_amount, facing = ndv * ndv;
  if (u_kind == ARROWS) {
    vec4 arm = smoothstep(vec4(0.32), vec4(0.60), vec4(v_local.y, v_local.x, -v_local.y, -v_local.x)) * u_arms;
    g = max(max(arm.x, arm.y), max(arm.z, arm.w));
  }
  c = c * (1.0 - 0.35 * g) + (u_glow * (0.13 + 0.50 * facing) + vec3(0.05) * facing * facing) * g * (0.35 + 0.65 * open) + shine;
  c *= 1.12;
  c = (c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14);
  f_color = vec4(pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
}
"""

DEPTH_FS = "#version 330\nvoid main(){}"

SCREEN_VS = """
#version 330
in vec2 in_pos; out vec2 v_uv;
void main(){ v_uv = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }
"""

# The room: night, with a violet light behind the model, some petrol from the top left,
# and the warm light of whatever is chosen.
BACK_FS = """
#version 330
uniform sampler2D u_image;
uniform vec2 u_center; uniform float u_aspect; uniform float u_floor; uniform float u_scale; uniform float u_time; uniform vec3 u_lamp;
in vec2 v_uv; out vec4 f_color;
float noise(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
float pool(vec2 p, vec2 at, vec2 wide){ vec2 q = (p - at) / wide; return exp(-dot(q, q)); }
void main(){
  vec2 s = v_uv * 2.0 - 1.0, p = s * vec2(u_aspect, 1.0), m = u_center * vec2(u_aspect, 1.0);
  vec2 drift = vec2(sin(u_time * 0.11), cos(u_time * 0.083)) * 0.10;
  vec3 c = mix(vec3(0.030, 0.031, 0.056), vec3(0.052, 0.054, 0.094), v_uv.y);
  c += vec3(0.185, 0.150, 0.440) * 0.62 * pool(p, m + vec2(0.05, 0.10) + drift, vec2(1.35, 0.95));
  c += vec3(0.300, 0.110, 0.330) * 0.30 * pool(p, m + vec2(0.85, -0.35) - drift, vec2(0.95, 0.75));
  c += vec3(0.020, 0.150, 0.200) * 0.55 * pool(p, vec2(-u_aspect, 1.0) + drift, vec2(1.25, 0.95));
  c += vec3(0.460, 0.255, 0.060) * 0.55 * u_lamp.z * pool(s, u_lamp.xy, vec2(0.62, 0.80));
  vec2 f = (p - m - vec2(0.0, -0.80 * u_scale)) / vec2(1.00 * u_scale, 0.12 * u_scale);
  c *= 1.0 - 0.70 * u_floor * exp(-dot(f, f) * 1.5);
  vec4 model = texture(u_image, v_uv);
  c = model.rgb + c * (1.0 - model.a);
  f_color = vec4(c + (noise(gl_FragCoord.xy) - 0.5) / 255.0, 1.0);
}
"""

BLUR_FS = """
#version 330
uniform sampler2D u_image; uniform vec2 u_step;
in vec2 v_uv; out vec4 f_color;
void main(){
  vec3 c = texture(u_image, v_uv).rgb * 0.1964;   // seventeen points with nine looks, each between two of them
  float at[4] = float[](1.4118, 3.2941, 5.1765, 7.0588), much[4] = float[](0.2969, 0.0945, 0.0104, 0.0);
  for (int i = 0; i < 4; i++)
    c += (texture(u_image, v_uv + u_step * at[i]).rgb + texture(u_image, v_uv - u_step * at[i]).rgb) * much[i];
  f_color = vec4(c, 1.0);
}
"""

HALO_VS = """
#version 330
uniform mat4 u_vp; uniform vec3 u_at; uniform vec3 u_right; uniform vec3 u_up; uniform float u_size;
in vec2 in_pos; out vec2 v_uv;
void main(){ v_uv = in_pos; gl_Position = u_vp * vec4(u_at + (u_right * in_pos.x + u_up * in_pos.y) * u_size, 1.0); }
"""

HALO_FS = """
#version 330
uniform vec3 u_color; uniform float u_amount;
in vec2 v_uv; out vec4 f_color;
void main(){
  float a = pow(max(0.0, 1.0 - length(v_uv)), 2.6) * u_amount;
  f_color = vec4(u_color * a * 0.42, 0.0);
}
"""

# A sheet of glass with everything that belongs to it: shadow or glow around it, the blurred
# room behind it, and an edge that catches the light from above.
PANE_VS = """
#version 330
uniform vec4 u_box; uniform vec2 u_screen; uniform float u_unit;
in vec2 in_pos; out vec2 v_at;
void main(){
  vec2 half_ = u_box.zw * 0.5, p = in_pos * (half_ + 64.0 * u_unit);
  v_at = p;
  vec2 s = (u_box.xy + half_ + p) / u_screen;
  gl_Position = vec4(s.x * 2.0 - 1.0, 1.0 - s.y * 2.0, 0.0, 1.0);
}
"""

PANE_FS = """
#version 330
uniform sampler2D u_behind; uniform vec4 u_box; uniform vec2 u_screen; uniform float u_unit;
uniform float u_radius; uniform float u_opacity; uniform float u_gold; uniform float u_dark; uniform float u_lift; uniform vec3 u_touch;
in vec2 v_at; out vec4 f_color;
float box(vec2 p, vec2 b, float r){ vec2 q = abs(p) - b + r; return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r; }
void main(){
  vec2 half_ = u_box.zw * 0.5, t = v_at / half_ * 0.5 + 0.5;
  float d = box(v_at, half_, u_radius), inside = clamp(0.5 - d, 0.0, 1.0);

  // around it
  float below = box(v_at - vec2(0.0, 10.0 * u_unit), half_, u_radius);
  vec4 c = vec4(0.0, 0.0, 0.0, 0.42 * u_lift * (1.0 - u_gold) * exp(-pow(max(below, 0.0) / (20.0 * u_unit), 1.4)));
  float shine = u_gold * exp(-max(d, 0.0) / (17.0 * u_unit));
  c += vec4(vec3(1.0, 0.60, 0.14) * 0.42 * shine, 0.10 * shine);

  // the glass
  vec2 uv = (u_box.xy + half_ + v_at) / u_screen;
  vec3 behind = texture(u_behind, vec2(uv.x, 1.0 - uv.y)).rgb;
  vec3 glass = mix(behind * 1.15, mix(vec3(0.115, 0.118, 0.190), vec3(0.052, 0.054, 0.092), t.y), u_dark);
  glass += vec3(0.055, 0.056, 0.075) * (1.0 - smoothstep(0.0, 0.55, t.y));
  vec3 gold = mix(vec3(1.0, 0.835, 0.42), vec3(0.965, 0.610, 0.095), clamp(t.y * 0.85 + t.x * 0.25, 0.0, 1.0));
  gold += vec3(0.10, 0.09, 0.06) * (1.0 - smoothstep(0.0, 0.5, t.y));
  vec3 body = mix(glass, gold, u_gold);
  float reach = u_touch.z * length(u_box.zw), from = length(v_at + half_ - u_touch.xy);
  body += vec3(0.40) * (1.0 - u_touch.z) * step(0.001, u_touch.z) * smoothstep(reach + 2.0, reach - 14.0 * u_unit, from);

  // its edge
  float rim = clamp(1.0 - abs(d + 0.75 * u_unit) / (0.75 * u_unit), 0.0, 1.0);
  float up = 1.0 - smoothstep(0.0, 1.0, t.y);
  body = mix(body, vec3(1.0), rim * mix(0.05 + 0.24 * up * (0.55 + 0.45 * (1.0 - t.x)), 0.10 + 0.55 * up, u_gold));

  c = mix(c, vec4(body, 1.0), inside);
  f_color = c * u_opacity;
}
"""
