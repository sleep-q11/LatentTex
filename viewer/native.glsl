in vec2 screen;
out vec4 result;
flat in int asset;
struct Surface { vec3 base; vec3 n; vec3 arm; };
layout(std430,binding=0) readonly buffer Textures { uvec2 handles[]; };
#ifdef NEURAL_TILE
layout(std430,binding=1) readonly buffer Heads { float weights[]; };

vec2 predict(vec3 color,vec2 xy,float z) {
    int offset=146*asset;
    float x[6]=float[6](color.r*2.-1.,color.g*2.-1.,color.b*2.-1.,xy.x,xy.y,z*2.-1.);
    vec2 result=vec2(weights[offset+144],weights[offset+145]);
    for(int i=0;i<16;i++){
        float h=weights[offset+96+i];
        for(int j=0;j<6;j++)h+=weights[offset+6*i+j]*x[j];
        result+=max(0.,h)*vec2(weights[offset+112+i],weights[offset+128+i]);
    }
    return 1./(1.+exp(-result));
}
#endif

Surface candidate(vec2 uv) {
    int k=3*asset;
    vec3 color=texture(sampler2D(handles[k]),uv).rgb;
    vec2 xy=2.*texture(sampler2D(handles[k+1]),uv).rg-1.;
    vec3 n=normalize(vec3(xy,sqrt(max(0.,1.-dot(xy,xy)))));
#ifdef NEURAL_TILE
#ifdef NO_GRID
    float z=.5;
#else
    float z=texture(sampler2D(handles[k+2]),uv).r;
#endif
    vec3 arm=vec3(1.,predict(color,xy,z));
#else
    vec3 arm=texture(sampler2D(handles[k+2]),uv).rgb;
#endif
    return Surface(color,n,arm);
}
