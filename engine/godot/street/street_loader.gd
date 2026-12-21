extends "res://loader.gd"

func get_shader(_mode:String) -> Shader:
    if not shaders.has("street"):
        var shader:=Shader.new()
        var source:=FileAccess.get_file_as_string("res://material.gdshader.txt")
        shader.code=source.replace("@FEATURE@","GATED\n#define STREET").replace("@LIGHTING@",shader_body)
        shaders.street=shader
    return shaders.street
