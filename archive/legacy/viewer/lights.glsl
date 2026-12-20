uniform bool night,mirror;
uniform sampler2D reflection;
uniform mat4 reflectedVP;
uniform vec4 plane;

// World-space lamp positions measured on the ORCA exterior mesh.
const vec4 lights[] = vec4[](
 vec4(-13.07,4.16,16.69,13),vec4(-15.30,4.16,7.87,13),
 vec4(-20.60,4.16,14.14,9),vec4(-3.15,4.16,20.72,11),vec4(-22.90,4.,2.41,12),
 vec4(-9.37,2.53,14.06,2.6),vec4(-6.49,2.53,15.2,2.6),vec4(-3.66,2.53,16.33,2.6),
 vec4(-11.93,2.53,7.35,2.6),vec4(-10.59,2.53,4.85,2.6),
 vec4(-11.39,2.71,12.83,.65),vec4(-12.76,2.69,9.84,.65),
 vec4(-10.,4.12,14.1,.56),vec4(-7.5,4.12,15.1,.56),vec4(-5.58,4.12,15.9,.56),
 vec4(-11.48,4.12,5.63,.56),vec4(-12.5,4.12,7.8,.56),vec4(-10.4,4.12,3.7,.56),
 vec4(-13.76,3.67,10.19,.9),vec4(-12.84,3.63,13.97,.9),
 vec4(-11.71,3.72,13.18,.9),vec4(-12.21,4.03,6.75,.9),
 vec4(-14.02,3.60,14.80,.9),vec4(-15.29,3.57,10.66,.9));

vec3 brdf(vec3 L,vec3 n,vec3 V,vec3 base,vec3 f0,float r) {
    float nl=max(dot(n,L),0.),nv=max(dot(n,V),.015);
    vec3 h=normalize(L+V);
    float nh=clamp(dot(n,h),0.,1.),vh=clamp(dot(V,h),0.,1.);
    float a=r*r,k=(r+1.)*(r+1.)*.125;
    float d=1.+(a*a-1.)*nh*nh;
    float g=.25/((nl*(1.-k)+k)*(nv*(1.-k)+k));
    vec3 f=f0+(1.-f0)*pow(1.-vh,5.);
    return ((1.-f)*base+f*a*a*g/(d*d))*nl;
}
