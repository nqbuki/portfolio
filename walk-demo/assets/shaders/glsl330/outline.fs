#version 330

// 輪郭線の色：その場所のテクスチャの色を暗くした色（白い服は灰色っぽい線、黒い髪は黒い線になる）。

in vec2 fragTexCoord;

uniform sampler2D texture0;
uniform vec4 colDiffuse;
uniform vec4 outlineColor;  // rgb：暗くする割合、a：テクスチャの色をどれだけ混ぜるか

out vec4 finalColor;

void main()
{
    vec4 texel = texture(texture0, fragTexCoord);
    if (texel.a < 0.5) discard;
    vec3 base = mix(vec3(1.0), texel.rgb*colDiffuse.rgb, outlineColor.a);
    finalColor = vec4(base*outlineColor.rgb, 1.0);
}
