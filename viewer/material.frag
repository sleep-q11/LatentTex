#version 330
in vec2 screen;
out vec4 result;
#ifdef MULTI
flat in int asset;
#ifdef VECTOR
struct Head { vec4 a[64]; vec2 b[16]; vec3 c[3]; };
layout(std430,binding=1) readonly buffer Weights { Head heads[]; };
#define wide heads[asset].a
#define tail heads[asset].b
#define bias heads[asset].c
#endif
#ifdef LAYERED
layout(std430,binding=0) readonly buffer Images { uvec4 entry[]; };
#define arrayMap(i) sampler2DArray(entry[i].xy)
#define arrayUV(i,uv) vec3(uv,float(entry[i].z))
#define codes usampler2DArray(entry[asset].xy)
#else
layout(std430,binding=0) readonly buffer Images { uvec2 handles[]; };
#ifdef BCF
#define features0 sampler2D(handles[2*asset])
#define features1 sampler2D(handles[2*asset+1])
#elif defined(GATHER)
#define codes usampler2DArray(handles[asset])
#else
#define bcColor sampler2D(handles[3*asset])
#define bcXY sampler2D(handles[3*asset+1])
#define bcArm sampler2D(handles[3*asset+2])
#endif
#endif
uniform int channel;
uniform float lightAngle, exposure;
#else
#ifdef BCF
uniform sampler2D features0, features1;
#elif defined(GATHER)
uniform usampler2DArray codes;
#else
uniform usampler2D codes;
#endif
uniform sampler2D baseMap, normalMap, armMap;
uniform sampler2D bcColor, bcXY, bcArm;
uniform bool useBC;
uniform int bits, model, channel, viewMode, probe;
uniform float w[297], low[6], stepSize[6];
#ifdef VECTOR
uniform vec4 wide[64];
uniform vec2 tail[16];
uniform vec3 bias[3];
#endif
uniform vec2 size, pan, offset;
uniform float zoom, split, lightAngle, exposure;
uniform vec3 lighting;
#endif
const float pi=3.14159265;
struct Surface { vec3 base; vec3 n; vec3 arm; };

vec3 safeNormal(vec3 v) {
    return dot(v,v)>1e-14 ? normalize(v) : vec3(0,0,1);
}
#ifndef TRADITIONAL
vec3 sigmoid(vec3 x) { return 1.0/(1.0+exp(-x)); }

// Each byte holds two features at the same texel. Interpolate AFTER unpacking.
#if !defined(GATHER) && !defined(BCF)
uint fetch(ivec2 p,int layer,int side) {
    ivec2 q=(p+side)%side;
    return texelFetch(codes, q+ivec2(0,layer*side), 0).r;
}
#endif
float bilinear(uvec4 a,vec2 t) {
    vec4 v=vec4(a);
    return mix(mix(v.x,v.y,t.x),mix(v.z,v.w,t.x),t.y);
}
Surface neural(vec2 uv) {
#ifdef BCF
#ifdef LAYERED
    vec3 a=textureLod(arrayMap(2*asset),arrayUV(2*asset,uv),0.).rgb;
    vec3 b=textureLod(arrayMap(2*asset+1),arrayUV(2*asset+1,uv),0.).rgb;
#else
    vec3 a=textureLod(features0,uv,0.).rgb;
    vec3 b=textureLod(features1,uv,0.).rgb;
#endif
    float z[6]=float[6](a.x,a.y,a.z,b.x,b.y,b.z);
#else
    int side=textureSize(codes,0).x;
    vec2 p=fract(uv)*float(side)-0.5;
    ivec2 q=ivec2(floor(p));
    vec2 t=fract(p);
    float z[6];
#ifdef FOUR
    for(int i=0;i<3;++i) {
#ifdef GATHER
        // Gather at the footprint center to avoid rounding across texel boundaries.
        float slice=float(i);
#ifdef LAYERED
        slice+=float(entry[asset].z);
#endif
        uvec4 b=textureGather(codes,vec3((vec2(q)+1.)/float(side),slice)).wzxy;
#else
        uvec4 b=uvec4(fetch(q,i,side),fetch(q+ivec2(1,0),i,side),
                       fetch(q+ivec2(0,1),i,side),fetch(q+ivec2(1),i,side));
#endif
        z[2*i]=bilinear(b & 15u,t);
        z[2*i+1]=bilinear(b >> 4u,t);
    }
#else
    for(int i=0;i<(bits==4 ? 3:6);++i) {
        uvec4 b=uvec4(fetch(q,i,side),fetch(q+ivec2(1,0),i,side),
                       fetch(q+ivec2(0,1),i,side),fetch(q+ivec2(1),i,side));
        if(bits==4) {
            z[2*i]=bilinear(b & 15u,t);
            z[2*i+1]=bilinear(b >> 4u,t);
        } else z[i]=bilinear(b,t);
    }
#endif
#ifndef FUSED
    for(int i=0;i<6;++i) z[i]=low[i]+stepSize[i]*z[i];
#endif
#endif
    float y[9];
#ifdef VECTOR
    vec4 h[4];
    for(int i=0;i<4;++i) {
        vec4 s=wide[24+i];
        for(int j=0;j<6;++j) s+=wide[4*j+i]*z[j];
        h[i]=max(s,vec4(0));
    }
    vec2 last=tail[6];
    for(int j=0;j<6;++j) last+=tail[j]*z[j];
    last=max(last,vec2(0));
    for(int i=0;i<9;++i){
        float s=bias[i/3][i%3]+dot(tail[7+i],last);
        for(int j=0;j<4;++j) s+=dot(wide[28+4*i+j],h[j]);
        y[i]=s;
    }
#else
    float h[18];
    for(int i=0;i<18;++i){
        float s=w[108+i];
        for(int j=0;j<6;++j) s+=w[6*i+j]*z[j];
        h[i]=max(s,0.);
    }
    for(int i=0;i<9;++i){
        float s=w[288+i];
        for(int j=0;j<18;++j) s+=w[126+18*i+j]*h[j];
        y[i]=s;
    }
#endif
    return Surface(sigmoid(vec3(y[0],y[1],y[2])),
                   safeNormal(vec3(y[3],y[4],y[5]+1.)),
                   sigmoid(vec3(y[6],y[7],y[8])));
}
#endif
#ifndef MULTI
Surface original(vec2 uv) {
    return Surface(texture(baseMap,uv).rgb,safeNormal(texture(normalMap,uv).rgb),
                   texture(armMap,uv).rgb);
}
#endif
Surface candidate(vec2 uv) {
#if defined(MULTI) && !defined(TRADITIONAL)
    return neural(uv);
#else
#ifndef MULTI
    if(!useBC) return neural(uv);
#endif
#ifdef LAYERED
    vec2 xy=2.*texture(arrayMap(3*asset+1),arrayUV(3*asset+1,uv)).rg-1.;
    vec3 color=texture(arrayMap(3*asset),arrayUV(3*asset,uv)).rgb;
    vec3 arm=texture(arrayMap(3*asset+2),arrayUV(3*asset+2,uv)).rgb;
#else
    vec2 xy=2.*texture(bcXY,uv).rg-1.;
    vec3 color=texture(bcColor,uv).rgb, arm=texture(bcArm,uv).rgb;
#endif
    float z=sqrt(max(0.,1.-dot(xy,xy)));
    return Surface(color,safeNormal(vec3(xy,z)),arm);
#endif
}

// Direct GGX lighting, Lambert diffuse and an approximate studio fill.
vec3 shade(Surface m, mat3 frame) {
    if(channel==1) return m.base;
    if(channel==2) return m.n*.5+.5;
    if(channel==3) return m.arm;
    if(channel>3) return vec3(m.arm[channel-4]);
    vec3 N=frame*m.n, V=vec3(0,0,1);
    vec3 L=normalize(vec3(sin(lightAngle),.62,cos(lightAngle)));
    vec3 H=normalize(V+L);
    float nl=max(dot(N,L),0.), nv=max(dot(N,V),.001), nh=max(dot(N,H),0.);
    float a=pow(max(m.arm.g,.09),2.), a2=a*a;
    float d=nh*nh*(a2-1.)+1.;
    float D=a2/(pi*d*d);
    float vis=.5/max(.0001,nl*sqrt(nv*nv*(1.-a2)+a2)+nv*sqrt(nl*nl*(1.-a2)+a2));
    vec3 c=mix(pow((m.base+.055)/1.055,vec3(2.4)),m.base/12.92,lessThan(m.base,vec3(.04045)));
    vec3 f0=mix(vec3(.04),c,m.arm.b);
    vec3 F=f0+(1.-f0)*pow(max(1.-dot(V,H),0.),5.);
    vec3 rgb=((1.-F)*c*(1.-m.arm.b)/pi+F*D*vis)*nl*4.4;
    vec3 fill=m.arm.r*(.22+.16*N.y)*c + vec3(.14,.18,.23)*pow(1.-nv,3.);
#ifdef MULTI
    rgb+=fill;
#else
    rgb=rgb*lighting.x+fill*lighting.y;
#endif
    rgb*=exp2(exposure);
    return pow(max(rgb/(1.+rgb),vec3(0)),vec3(1./2.2));
}

void main(){
#ifdef MULTI
    result=vec4(shade(candidate(vec2(screen.x,1.-screen.y)),mat3(1.)),1.);
#else
    vec2 uv=screen+offset;
    if(probe>0) {
        Surface s=candidate(uv);
        result=vec4(probe==1?s.base:(probe==2?s.n:s.arm),1);
        return;
    }
    vec2 p=(screen-.5)*2.*vec2(size.x/size.y,1.)/zoom;
    mat3 frame=mat3(1.);
    if(model==1) {
        float r=length(p);
        if(r>1.){
            float shadow=exp(-5.*p.x*p.x-100.*pow(abs(p.y+1.02),2.));
            result=vec4(vec3(.085,.105,.135)+.085*exp(-r*r*.6)-.055*shadow,1);
            return;
        }
        vec3 n=vec3(p,sqrt(max(1.-r*r,0.)));
        float a=pan.y*pi;
        vec3 axis=vec3(0,cos(a),sin(a));
        vec3 t=normalize(cross(axis,n)+vec3(1e-7,0,0));
        frame=mat3(t,cross(n,t),n);
        uv=vec2(atan(n.x,dot(n,vec3(0,-sin(a),cos(a)))),
                -asin(clamp(dot(n,axis),-1.,1.)))/pi+.5+vec2(pan.x,0);
    } else {
        if(model==2) {
            float c=cos(lighting.z), s=sin(lighting.z);
            frame=mat3(vec3(c,0,-s),vec3(0,1,0),vec3(s,0,c));
            p.x/=c;
        }
        uv=vec2(p.x,-p.y)*.5+.5+pan;
        if(model==3) {
            // Orthographic height field z=0.12 sin(2pi x) cos(2pi y).
            vec2 a=2.*pi*p;
            float dx=.24*pi*cos(a.x)*cos(a.y), dy=-.24*pi*sin(a.x)*sin(a.y);
            vec3 n=normalize(vec3(-dx,-dy,1)), t=normalize(vec3(1,0,dx));
            frame=mat3(t,cross(n,t),n);
        }
    }
    if(viewMode==3){
        vec3 e=abs(shade(original(uv),frame)-shade(candidate(uv),frame));
        float d=clamp(10.*max(e.x,max(e.y,e.z)),0.,1.);
        result=vec4(smoothstep(.12,.7,d),d*d,.14+.45*sin(pi*d),1.);
    } else {
        bool ref=viewMode==0 || (viewMode==2 && screen.x<split);
        if(ref) result=vec4(shade(original(uv),frame),1.);
        else result=vec4(shade(candidate(uv),frame),1.);
        if(viewMode==2 && abs(screen.x-split)*size.x<1.) result=vec4(.33,.97,.78,1.);
    }
#endif
}
