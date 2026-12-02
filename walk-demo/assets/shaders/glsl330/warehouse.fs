#version 330

// 写真の素材を貼った面（廃倉庫のステージ用）。このデモのために書いたもの（lighting.vs と組み合わせて使う）。
// - 模様は世界の座標から決める（面の向きに合わせて xz / zy / xy）。どんな大きさの箱でも同じ細かさで並ぶ
// - 凹凸（法線の画像）で光の当たり方を変える
// - 天窓からの日の光（向きのある光）と、影（光から見た深さの画像 shadowMap）
// - 環境光と、遠いところを暗くする霧

in vec3 fragPosition;
in vec2 fragTexCoord;
in vec4 fragColor;
in vec3 fragNormal;

uniform sampler2D texture0;   // 色
uniform sampler2D texture1;   // 法線（OpenGL 形式）
uniform sampler2D shadowMap;  // 光から見た深さ
uniform vec4 colDiffuse;

uniform float tileSize;       // 模様1枚の大きさ [m]
uniform float normalStrength; // 凹凸の強さ
uniform vec3 sunDir;          // 日の光が進む向き
uniform vec3 sunColor;
uniform vec3 ambientColor;
uniform vec3 viewPos;
uniform mat4 lightVP;         // 世界の座標 -> 光から見た座標
uniform int shadowMapResolution;
uniform vec3 fogColor;
uniform float fogDensity;

out vec4 finalColor;

float shadowAt(vec3 worldPos, vec3 n)
{
    vec4 p = lightVP*vec4(worldPos + n*0.03, 1.0);
    p.xyz /= p.w;
    p.xyz = p.xyz*0.5 + 0.5;
    if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
    float bias = 0.0015;
    float lit = 0.0;
    vec2 texel = vec2(1.0/float(shadowMapResolution));
    for (int x = -1; x <= 1; x++)
        for (int y = -1; y <= 1; y++)
        {
            float d = texture(shadowMap, p.xy + vec2(x, y)*texel).r;
            lit += (p.z - bias > d) ? 0.0 : 1.0;
        }
    return lit/9.0;
}

void main()
{
    vec3 n = normalize(fragNormal);
    vec3 an = abs(n);
    // 面の向きに合わせて模様の座標と、その面の「横」「縦」の向きを決める
    vec2 uv;
    vec3 t, b;
    if (an.y >= an.x && an.y >= an.z) { uv = fragPosition.xz; t = vec3(1, 0, 0); b = vec3(0, 0, 1); }
    else if (an.x >= an.z) { uv = vec2(fragPosition.z, -fragPosition.y); t = vec3(0, 0, 1); b = vec3(0, -1, 0); }
    else { uv = vec2(fragPosition.x, -fragPosition.y); t = vec3(1, 0, 0); b = vec3(0, -1, 0); }
    uv /= tileSize;

    vec4 albedo = texture(texture0, uv)*colDiffuse*fragColor;
    vec3 nm = texture(texture1, uv).rgb*2.0 - 1.0;
    nm.xy *= normalStrength;
    vec3 N = normalize(t*nm.x + b*(-nm.y) + n*nm.z);

    vec3 L = normalize(-sunDir);
    float ndl = max(dot(N, L), 0.0);
    float shadow = shadowAt(fragPosition, n);
    vec3 V = normalize(viewPos - fragPosition);
    vec3 H = normalize(L + V);
    float spec = pow(max(dot(N, H), 0.0), 24.0)*0.12;
    // 環境光は上を向いた面ほど明るい（天井から回り込む光）
    float sky = 0.65 + 0.35*N.y;
    vec3 color = albedo.rgb*(ambientColor*sky + sunColor*ndl*shadow) + sunColor*spec*shadow;

    float dist = length(viewPos - fragPosition);
    float fog = 1.0 - exp(-fogDensity*dist);
    color = mix(color, fogColor, clamp(fog, 0.0, 1.0));
    finalColor = vec4(color, albedo.a);
}
