#version 450
#extension GL_ARB_shader_draw_parameters : require
in vec3 xyz,normal;
in vec4 tangent;
in vec2 uv;
in float slot;
out vec2 screen;
out vec3 world,N;
out vec4 T;
flat out int asset,material;
uniform mat4 VP;
void main(){
    gl_Position=VP*vec4(xyz,1.);
    world=xyz;
    N=normal;
    T=tangent;
    screen=uv;
    asset=gl_DrawIDARB;
    material=int(slot);
}
