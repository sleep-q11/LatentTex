// Two normalized RGBA coefficient maps shared by all states of this material.
in vec2 screen;
out vec4 result;
uniform highp sampler2D gridA, gridB, curves, delayMap;
uniform int last, profile, mode;
uniform float stage, lightAngle;
uniform float knots[20];

float reconstruct(int row, int k, int j, float u, vec4 a, vec4 b) {
    vec4 low = mix(texelFetch(curves,ivec2(row*3,k),0),texelFetch(curves,ivec2(row*3,j),0),u);
    vec4 high = mix(texelFetch(curves,ivec2(row*3+1,k),0),texelFetch(curves,ivec2(row*3+1,j),0),u);
    float bias = mix(texelFetch(curves,ivec2(row*3+2,k),0).x,texelFetch(curves,ivec2(row*3+2,j),0).x,u);
    return clamp(dot(low,a)+dot(high,b)+bias,0.,1.);
}

vec3 renderAt(int k, int j, float u, vec4 a, vec4 b, vec3 light) {
    vec3 kd = vec3(reconstruct(0,k,j,u,a,b),reconstruct(1,k,j,u,a,b),reconstruct(2,k,j,u,a,b));
    vec3 params = vec3(reconstruct(3,k,j,u,a,b),reconstruct(4,k,j,u,a,b),reconstruct(5,k,j,u,a,b));
    return weatherShade(kd,params,profile,light);
}

void main() {
    vec2 uv = vec2(screen.x,1.-screen.y);
    float t = clamp(stage-texture(delayMap,uv).r,0.,1.);
    int j = 1;
    for(int i=1;i<20;i++){
        j=i;
        if(i>=last || t<=knots[i]) break;
    }
    float f = (t-knots[j-1])/(knots[j]-knots[j-1]);
    vec4 a = texture(gridA,uv), b = texture(gridB,uv);
    vec3 light = vec3(sin(lightAngle),0.,cos(lightAngle));
    vec3 mainColor = renderAt(j-1,j,f,a,b,light);
    if(t==0. || t==1.){
        result=vec4(mode==2 ? vec3(0.) : mainColor,1.);
    } else if(mode==0){
        result=vec4(mainColor,1.);
    } else {
        vec3 simplified = renderAt(0,last,t,a,b,light);
        result=vec4(mode==1 ? simplified : min(abs(mainColor-simplified)*6.,vec3(1.)),1.);
    }
}
