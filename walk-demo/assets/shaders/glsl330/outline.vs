#version 330

// 輪郭線（アニメ調の線）：モデルを法線の向きに少しふくらませて、裏面だけを暗い色で描く。
// このデモのために書いたもの（outline.fs と組み合わせて使う）。

in vec3 vertexPosition;
in vec2 vertexTexCoord;
in vec3 vertexNormal;

uniform mat4 mvp;
uniform float outlineWidth;  // ふくらませる量（モデルの単位）

out vec2 fragTexCoord;

void main()
{
    fragTexCoord = vertexTexCoord;
    gl_Position = mvp*vec4(vertexPosition + normalize(vertexNormal)*outlineWidth, 1.0);
}
