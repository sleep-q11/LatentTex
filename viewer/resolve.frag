#version 450
in vec2 uv;
out vec4 result;
uniform sampler2D hdr,zbuf;
uniform bool night;
float distanceAt(vec2 p){
    return .06/(1.-texture(zbuf,p).r*(1.-.06/110.));
}
void main(){
    vec2 px=1./textureSize(hdr,0);
    float z=distanceAt(uv);
    // Paired taps cancel first-order slopes on a tilted plane.
    float occ=0.;
    vec2 a=vec2(.8,.6);
    for(int i=0;i<16;i++){
        float radius=float(i+1)/16.;
        vec2 offset=a*px*clamp(.28/z*textureSize(hdr,0).y,6.,92.)*radius;
        vec2 dz=z-vec2(distanceAt(uv+offset),distanceAt(uv-offset));
        vec2 o=clamp(dz/(z*length(offset)+.001),-1.,1.)*(1.-smoothstep(.09,.56,abs(dz)));
        occ+=max(0.,o.x+o.y-.12);
        a=mat2(.36236,.93204,-.93204,.36236)*a;
    }
    vec3 rgb=textureLod(hdr,uv,1.).rgb*exp(-occ*.06);
    vec3 halo=vec3(0.);
    for(int i=2;i<=7;i++){
        vec3 tap=textureLod(hdr,uv,float(i)).rgb;
        halo+=max(tap-.26,0.);
    }
    rgb+=halo*(night?.042:.011);
    rgb*=1.-.31*dot(uv-.5,uv-.5)*2.;
    rgb=pow(clamp(rgb*(2.51*rgb+.03)/(rgb*(2.43*rgb+.59)+.14),0.,1.),vec3(1./2.2));
    result=vec4(rgb,texelFetch(hdr,ivec2(gl_FragCoord.xy)*2,0).a);
}
