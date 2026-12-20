// Appended to the existing 2K sampling functions for each shader family.
in vec3 world,N;
in vec4 T;
flat in int material;
uniform vec3 eye,sun;
uniform mat4 lightVP;
uniform sampler2DShadow depthTex;
uniform int highlight;
uniform float ev;
#ifdef FIXED
uniform sampler2DArray fixedTex;
layout(std430,binding=2) readonly buffer Params {vec4 data[];};
#endif
#ifdef ORIGINAL
uniform sampler2DArray originals;
#endif
float visibility(vec3 n) {
    vec4 proj=lightVP*vec4(world+n*.016,1.);
    vec3 v=proj.xyz*.5+.5;
    if(any(greaterThan(abs(v.xy-.5),vec2(.497))))return 1.;
    float total=0.;
    for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++)
        total+=texture(depthTex,v+vec3(vec2(i,j)/4096.,-.00032));
    return total/9.;
}
void main(){
    vec3 n=normalize(N), V=normalize(eye-world);
    if(dot(n,V)<0.)n=-n;
    vec3 t=normalize(T.xyz-dot(T.xyz,n)*n);
    mat3 frame=mat3(t,cross(n,t)*T.w,n);
    vec3 glow=vec3(0);
    float id=0.;
    bool glass=false;
    vec3 color;
    float rough,metal;
#ifdef FIXED
    vec4 param=data[2*material],extra=data[2*material+1];
    vec4 c=texture(fixedTex,vec3(screen,param.w));
    if(extra.w==1. && c.a<.45)discard;
    color=pow(c.rgb,vec3(2.2))*param.rgb;
    rough=.68;metal=.02;
    glow=extra.rgb*1.6;
    glass=extra.w>1.5;
#else
#ifdef ORIGINAL
    float layer=3.*float(asset);
    Surface m=Surface(texture(originals,vec3(screen,layer)).rgb,
                      normalize(texture(originals,vec3(screen,layer+1.)).rgb*2.-1.),
                      texture(originals,vec3(screen,layer+2.)).rgb);
#else
    Surface m=candidate(screen);
#endif
    n=normalize(frame*m.n);
    color=pow(m.base,vec3(2.2))*m.arm.r;
    rough=clamp(m.arm.g,.14,1.);
    metal=m.arm.b;
    id=float(material+1)/255.;
#endif
    float nl=max(dot(sun,n),0.);
    float nv=max(.01,dot(n,V));
    vec3 H=normalize(sun+V);
    float nh=max(dot(n,H),0.),vh=max(dot(V,H),0.);
    float a=rough*rough, k=(rough+1.)*(rough+1.)/8.;
    float d=1.+(a*a-1.)*nh*nh;
    float g=1./max(.0001,4.*(nl*(1.-k)+k)*(nv*(1.-k)+k));
    vec3 f0=mix(vec3(.04),color,metal);
    vec3 f=f0+(1.-f0)*pow(1.-vh,5.);
    float sunlit=visibility(normalize(N));
    vec3 direct=((1.-f)*(1.-metal)*color+f*a*a*g/(d*d))*nl*sunlit*vec3(2.2,1.73,1.24);
    vec3 ambient=mix(vec3(.25,.18,.145),vec3(.56,.68,.88),n.y*.5+.5);
    vec3 refl=reflect(-V,n);
    vec3 rgb=direct+color*ambient*(1.-metal)+f0*(.16+.35*max(refl.y,0.)) +glow;
    if(glass){
        vec3 window=mix(vec3(.022,.032,.044),vec3(.20,.33,.47),smoothstep(.05,.8,refl.y));
        rgb=window+vec3(.15,.17,.19)*pow(1.-nv,3.);
    }
    float distanceFog=max(0.,length(world-eye)-5.);
    float fog=1.-exp(-.00029*distanceFog*distanceFog);
    rgb=mix(rgb,vec3(.74,.87,1.05),fog);
    rgb*=exp2(ev);
    rgb=pow(clamp(rgb*(2.51*rgb+.03)/(rgb*(2.43*rgb+.59)+.14),0.,1.),vec3(1./2.2));
    if(highlight==1){
#ifdef NEURAL_TILE
        rgb=mix(rgb,vec3(.08,.97,.68),.42);
#else
        rgb=mix(vec3(dot(rgb,vec3(.299,.587,.114))),rgb,.18);
#endif
    }
    result=vec4(rgb,id);
}
