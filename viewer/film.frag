float side=dot(plane,vec4(world,1.));
    if(mirror && side<.035)discard;
    float nv=clamp(dot(n,V),0.,1.);
    vec3 R=reflect(-V,n);
    vec3 f0=mix(vec3(.038),color,metal);
    vec3 base=color*(1.-metal);
    bool road=material>=193 && material<=203;
    if(night && road)rough=clamp(rough*.65,.32,.72);
    vec3 ambient=night ? mix(vec3(.104,.052,.028),vec3(.065,.098,.143),n.y*.5+.5)
                       : mix(vec3(.245,.195,.164),vec3(.39,.51,.72),n.y*.5+.5);
    vec3 rgb=base*ambient+f0*ambient*(.3+max(R.y,0.));
    float shade=visibility(normalize(N));
    rgb+=brdf(sun,n,V,base,f0,rough)*shade*(night?vec3(.085,.1,.14):vec3(6.9,6.4,5.94));
    if(night){
        for(int i=0;i<lights.length();i++){
            vec3 u=lights[i].xyz-world;
            float d2=dot(u,u);
            float fall=max(0.,1.-d2/(i<5?125.:i<10?23.:7.));
            if(fall<=0.)continue;
            vec3 L=u*inversesqrt(max(d2,1e-5));
            vec3 tint=i<5?vec3(1.45,.53,.205):i<10?vec3(1.95,.82,.23):vec3(.73,.84,1.);
            if(i>=18)tint=(i==18||i==20)?vec3(.05,.72,.52):vec3(1.,.125,.024);
            if(i>=10 && i<18)fall*=max(0.,L.y);
            rgb+=brdf(L,n,V,base,f0,max(.24,rough))*tint*(lights[i].w*fall*fall/(d2+.115));
        }
    }
    if(glass){
        vec3 sky=mix(vec3(.018,.029,.044),vec3(.34,.53,.71),smoothstep(.04,.55,R.y));
        rgb=sky*(night?.12:.22)+.03*rgb;
        if(!mirror && abs(side)<.18 && abs(dot(normalize(N),plane.xyz))>.93){
            vec4 q=reflectedVP*vec4(world,1.);
            vec2 uv=.5+.5*q.xy/q.w;
            if(all(lessThan(abs(uv-.5),vec2(.5))))
                rgb+=min(textureLod(reflection,uv,0.).rgb,vec3(1.5))*(.064+.15*pow(1.-nv,3.));
        }
        if(night && material!=118)
            rgb+=vec3(.17,.057,.014)*(.5+.5*sin(floor(world.x*1.2)*8.+floor(world.y/3.)*31.));
    }
    if(material==214||material==216)rgb=vec3(15.,9.2,4.3)*(night?1.:.125);
    else if(material==55||material==228||material==213)rgb=vec3(11.,5.4,1.75)*(night?1.:.23);
    else if(material>=222&&material<=227)rgb=glow*(night?.43:.14);
    else if(material==212)rgb+=vec3(.85,.31,.055)*(night?1.:.2);
    else rgb+=glow*(night?.24:.04);
    float dist=max(0.,length(world-eye)-5.);
    rgb=mix(rgb,night?vec3(.057,.035,.04):vec3(1.18,1.43,1.7),1.-exp(-.00019*dist*dist));
    if(highlight==1){
#ifdef NEURAL_TILE
        rgb=mix(rgb,vec3(.08,.97,.68),.5);
#else
        rgb=mix(vec3(dot(rgb,vec3(.299,.587,.114))),rgb,.18);
#endif
    }
    result=vec4(rgb*exp2(ev),id);
#ifdef NATIVE_MIPS
    if(highlight==2){
        float lod=textureQueryLod(sampler2D(handles[3*asset]),screen).x;
        result=vec4(lod,0.,0.,id);
    }
#endif
}
