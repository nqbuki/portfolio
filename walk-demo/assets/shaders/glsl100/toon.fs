#version 100

precision mediump float;

// アニメ調（トゥーン）の塗り：テクスチャの色をそのまま使い、光の当たる側と影の側の2段階だけにする。
// VRM のキャラクター用。このデモのために書いたもの（lighting.vs と組み合わせて使う）。

varying vec3 fragPosition;
varying vec2 fragTexCoord;
varying vec4 fragColor;
varying vec3 fragNormal;

uniform sampler2D texture0;
uniform vec4 colDiffuse;
uniform vec3 toonLightDir;
uniform vec4 toonLightColor;
uniform float toonShade;

void main()
{
    vec4 texel = texture2D(texture0, fragTexCoord);
    if (texel.a < 0.5) discard;
    float ndl = dot(normalize(fragNormal), -normalize(toonLightDir));
    float lit = mix(toonShade, 1.0, smoothstep(-0.05, 0.15, ndl));
    vec3 base = texel.rgb*colDiffuse.rgb*fragColor.rgb;
    gl_FragColor = vec4(base*lit*toonLightColor.rgb, 1.0);
}
