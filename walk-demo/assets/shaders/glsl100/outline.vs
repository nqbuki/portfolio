#version 100

// 輪郭線（アニメ調の線）：モデルを法線の向きに少しふくらませて、裏面だけを暗い色で描く。このデモのために書いたもの。

attribute vec3 vertexPosition;
attribute vec2 vertexTexCoord;
attribute vec3 vertexNormal;

uniform mat4 mvp;
uniform float outlineWidth;

varying vec2 fragTexCoord;

void main()
{
    fragTexCoord = vertexTexCoord;
    gl_Position = mvp*vec4(vertexPosition + normalize(vertexNormal)*outlineWidth, 1.0);
}
