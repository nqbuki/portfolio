#version 100

precision mediump float;

// 写真の素材を貼った面（廃倉庫のステージ用）。glsl330 版から影を省いたもの。このデモのために書いたもの。

varying vec3 fragPosition;
varying vec2 fragTexCoord;
varying vec4 fragColor;
varying vec3 fragNormal;

uniform sampler2D texture0;
uniform sampler2D texture1;
uniform vec4 colDiffuse;
uniform float tileSize;
uniform float normalStrength;
uniform vec3 sunDir;
uniform vec3 sunColor;
uniform vec3 ambientColor;
uniform vec3 viewPos;
uniform vec3 fogColor;
uniform float fogDensity;

void main()
{
    vec3 n = normalize(fragNormal);
    vec3 an = abs(n);
    vec2 uv;
    vec3 t;
    vec3 b;
    if (an.y >= an.x && an.y >= an.z) { uv = fragPosition.xz; t = vec3(1.0, 0.0, 0.0); b = vec3(0.0, 0.0, 1.0); }
    else if (an.x >= an.z) { uv = vec2(fragPosition.z, -fragPosition.y); t = vec3(0.0, 0.0, 1.0); b = vec3(0.0, -1.0, 0.0); }
    else { uv = vec2(fragPosition.x, -fragPosition.y); t = vec3(1.0, 0.0, 0.0); b = vec3(0.0, -1.0, 0.0); }
    uv /= tileSize;
    vec4 albedo = texture2D(texture0, uv)*colDiffuse*fragColor;
    vec3 nm = texture2D(texture1, uv).rgb*2.0 - 1.0;
    nm.xy *= normalStrength;
    vec3 N = normalize(t*nm.x + b*(-nm.y) + n*nm.z);
    vec3 L = normalize(-sunDir);
    float ndl = max(dot(N, L), 0.0);
    float sky = 0.65 + 0.35*N.y;
    vec3 color = albedo.rgb*(ambientColor*sky + sunColor*ndl);
    float dist = length(viewPos - fragPosition);
    float fog = 1.0 - exp(-fogDensity*dist);
    gl_FragColor = vec4(mix(color, fogColor, clamp(fog, 0.0, 1.0)), albedo.a);
}
