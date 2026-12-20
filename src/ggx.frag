#version 450
in vec2 screen;
out vec4 result;
uniform int model,channel;
uniform float lightAngle,exposure,zoom;
uniform vec2 pan;
uniform vec3 lighting;
uniform sampler2D baseMap,xyMap,armMap;
const float pi=3.14159265;
struct Surface {vec3 base; vec3 n; vec3 arm;};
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
    vec2 uv=screen;
    vec2 p=(screen-.5)*2./zoom;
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

    vec2 xy=texture(xyMap,uv).rg*2.-1.;
    vec3 n=normalize(vec3(xy,sqrt(max(0.,1.-dot(xy,xy)))));
    result=vec4(shade(Surface(texture(baseMap,uv).rgb,n,texture(armMap,uv).rgb),frame),1.);
}
