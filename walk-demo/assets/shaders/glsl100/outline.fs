#version 100

precision mediump float;

// 輪郭線の色：その場所のテクスチャの色を暗くした色。

varying vec2 fragTexCoord;

uniform sampler2D texture0;
uniform vec4 colDiffuse;
uniform vec4 outlineColor;

void main()
{
    vec4 texel = texture2D(texture0, fragTexCoord);
    if (texel.a < 0.5) discard;
    vec3 base = mix(vec3(1.0), texel.rgb*colDiffuse.rgb, outlineColor.a);
    gl_FragColor = vec4(base*outlineColor.rgb, 1.0);
}
