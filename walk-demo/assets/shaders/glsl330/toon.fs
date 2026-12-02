#version 330

// アニメ調（トゥーン）の塗り：テクスチャの色をそのまま使い、光の当たる側と影の側の2段階だけにする。
// VRM のキャラクター用（lighting.fs のてかり・明るさの補正を使うと、肌がくすんだり白い服が単色に見えるため）。
// このデモのために書いたもの（lighting.vs と組み合わせて使う）。

in vec3 fragPosition;
in vec2 fragTexCoord;
in vec4 fragColor;
in vec3 fragNormal;

uniform sampler2D texture0;
uniform vec4 colDiffuse;
uniform vec3 toonLightDir;   // 光が進む向き
uniform vec4 toonLightColor; // 光の色（ステージごと）
uniform float toonShade;     // 影の側の明るさ（0〜1）

out vec4 finalColor;

void main()
{
    vec4 texel = texture(texture0, fragTexCoord);
    if (texel.a < 0.5) discard;  // 透明な部分は描かない
    float ndl = dot(normalize(fragNormal), -normalize(toonLightDir));
    float lit = mix(toonShade, 1.0, smoothstep(-0.05, 0.15, ndl));
    vec3 base = texel.rgb*colDiffuse.rgb*fragColor.rgb;
    finalColor = vec4(base*lit*toonLightColor.rgb, 1.0);
}
