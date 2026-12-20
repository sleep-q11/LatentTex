// Inputs are the six normalized delivery channels and an incident light in tangent space.
vec3 weatherShade(vec3 color, vec3 param, int profile, vec3 L) {
    vec3 kd = mix(pow((color+.055)/1.055, vec3(2.4)), color/12.92, lessThan(color, vec3(.04045)));
    vec3 V = vec3(0,0,1), H = normalize(L+V);
    vec3 radiance;
    if (profile==1) {
        // CAVE TSparamNew Sigma is the inverse squared width of the specular lobe.
        float ks = 4.*param.r*param.r, sigma = exp(param.g*log(1025.))-1.;
        float theta = acos(clamp(H.z,0.,1.));
        radiance = kd*L.z + vec3(.25*ks*exp(-sigma*theta*theta));
    } else {
        vec2 xy = param.rg*2.-1.;
        vec3 N = normalize(vec3(xy,sqrt(max(0.,1.-dot(xy,xy)))));
        float nl = max(dot(N,L),0.), nv = max(N.z,.001), nh = max(dot(N,H),0.);
        float a = pow(max(param.b,.09),2.), a2 = a*a;
        float d = nh*nh*(a2-1.)+1.;
        float D = a2/(3.14159265*d*d);
        float vis = .5/max(.0001,nl*sqrt(nv*nv*(1.-a2)+a2)+nv*sqrt(nl*nl*(1.-a2)+a2));
        float F = .04+.96*pow(max(1.-H.z,0.),5.);
        radiance = ((1.-F)*kd+3.14159265*F*D*vis)*nl;
    }
    vec3 rgb = 1.55*radiance+.18*kd;
    return pow(rgb/(1.+rgb),vec3(1./2.2));
}
