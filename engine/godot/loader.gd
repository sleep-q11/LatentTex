extends RefCounted

# A portable package has its own assets.json. Only the ntc route uses the SDK.
var base: String
var cli: String
var shader_body: String
var cache: String
var log_rows: Array = []
var payload_bytes := 0
var shaders: Dictionary = {}

func _init(path: String, sdk: String, source: String, cache_dir: String):
    base = path
    cli = sdk
    shader_body = source
    cache = cache_dir

func fail(message: String):
    push_error(message)
    (Engine.get_main_loop() as SceneTree).quit(1)

func manifest(mode: String) -> Array:
    var index = JSON.parse_string(FileAccess.get_file_as_string(base.path_join("bundles/%s/assets.json" % mode)))
    if index == null or index.mode != mode:
        fail("Invalid bundle " + mode)
        return []
    return index.materials

func transcode(folder: String, mat_id: String) -> String:
    var file := folder.path_join("material.ntc")
    var key := FileAccess.get_sha256(file)
    var target := cache.path_join(mat_id + "_" + key.left(16))
    var stamp := target.path_join("ready.txt")
    if FileAccess.file_exists(stamp) and FileAccess.get_file_as_string(stamp) == key:
        if FileAccess.file_exists(target.path_join("map00.dds")) and FileAccess.file_exists(target.path_join("map04.dds")):
            return target
    if key.is_empty() or not FileAccess.file_exists(cli):
        fail("Missing .ntc package or ntc-cli")
        return ""
    DirAccess.make_dir_recursive_absolute(target)
    var output := []
    var begin := Time.get_ticks_usec()
    var code := OS.execute(cli, [file, "--vk", "-D", "--no-dithering", "-B", "BC7", "--saveMips", "-i", target], output, true, false)
    var ms := (Time.get_ticks_usec()-begin)/1000.0
    var text := "\n".join(output)
    if code != 0 or not "CoopVec [Y]" in text or not FileAccess.file_exists(target.path_join("map04.dds")):
        fail("RTXNTC conversion failed " + text)
        return ""
    FileAccess.open(target.path_join("transcode.log"),FileAccess.WRITE).store_string(text)
    FileAccess.open(stamp,FileAccess.WRITE).store_string(key)
    log_rows.append({"material":mat_id,"ms":ms})
    return target

func read_dds(path: String, n: int, dxgi: int) -> Image:
    var bytes := FileAccess.get_file_as_bytes(path)
    if bytes.size()<148 or bytes.slice(0,4).get_string_from_ascii()!="DDS " or bytes.decode_u32(128)!=dxgi or bytes.decode_u32(12)!=n or bytes.decode_u32(16)!=n:
        fail("Unexpected DDS format " + path)
        return null
    var fmt: int = {98:Image.FORMAT_BPTC_RGBA, 83:Image.FORMAT_RGTC_RG, 80:Image.FORMAT_RGTC_R}[dxgi]
    var image := Image.create_from_data(n,n,true,fmt,bytes.slice(148))
    if image == null or image.get_mipmap_count()+1 != bytes.decode_u32(28):
        fail("Bad mip chain " + path)
        return null
    payload_bytes += image.get_data_size()
    return image

func array_texture(images: Array[Image]) -> Texture2DArray:
    var layers := Texture2DArray.new()
    if layers.create_from_images(images) != OK:
        fail("BC texture array upload failed")
        return null
    return layers

func gate_params(path: String) -> PackedVector4Array:
    var bytes := FileAccess.get_file_as_bytes(path)
    var data := PackedVector4Array()
    if bytes.size()!=176:
        fail("Bad gate parameters " + path)
        return data
    for i in 22:
        var v := Vector4.ZERO
        for j in 4:
            v[j] = bytes.decode_half(i*8+j*2)
        if i in [2,3]:
            v = Vector4.ONE / v
        data.append(v)
    return data

func gate_curves(bytes: PackedByteArray) -> PackedFloat32Array:
    # Each knot holds one normalized FP32 time followed by 104 FP16 values.
    var out := PackedFloat32Array()
    if bytes.size()%212!=0:
        fail("Invalid response timeline")
        return out
    for i in range(0,bytes.size(),212):
        out.append(bytes.decode_float(i))
        for j in 104:
            out.append(bytes.decode_half(i+4+j*2))
    return out

func lookup(path: String, pca: bool, gated := false) -> ImageTexture:
    # Uniform-time resampling keeps the pixel cost independent of the number of keys.
    var blob := FileAccess.get_file_as_bytes(path)
    var values := gate_curves(blob) if gated else blob.to_float32_array()
    var width := 104 if gated else (56 if pca else 1)
    var stride := width+1
    if values.size()<stride*2 or values.size()%stride!=0 or values[0]!=0 or values[-stride]!=1:
        fail("Bad timeline " + path)
        return null
    var data := PackedFloat32Array()
    data.resize(256*width)
    var j := stride
    for i in 256:
        var t := i/255.0
        while t>values[j]:
            j += stride
        var u := inverse_lerp(values[j-stride],values[j],t)
        for c in width:
            var dst := (int(c/4)*256+i)*4+c%4 if pca else i
            data[dst] = lerpf(values[j-stride+c+1], values[j+c+1], u)
    var image := Image.create_from_data(256,int(width/4) if pca else 1,false,Image.FORMAT_RGBAF if pca else Image.FORMAT_RF,data.to_byte_array())
    image.convert(Image.FORMAT_RGBAH if pca else Image.FORMAT_RH)
    payload_bytes += image.get_data_size()
    return ImageTexture.create_from_image(image)

func get_shader(mode: String) -> Shader:
    var kind: String = {"ntc":"BASIS","pca":"BASIS","gate":"GATED","curve":"CURVE","ends":"ENDS","five":"FIVE","ref":"REFERENCE"}[mode]
    if not shaders.has(kind):
        var shader := Shader.new()
        shader.code = FileAccess.get_file_as_string("res://material.gdshader.txt").replace("@FEATURE@",kind).replace("@LIGHTING@",shader_body)
        shaders[kind] = shader
    return shaders[kind]

func material(mode: String, item: Dictionary, time := -1) -> ShaderMaterial:
    var mat := ShaderMaterial.new()
    var folder := base.path_join("bundles/"+mode+"/"+str(item.id))
    if mode=="mix":
        mode = item.route
    elif mode.begins_with("gate_"):
        mode = "gate"
    elif mode.begins_with("base_"):
        mode = "ntc"
    mat.shader = get_shader(mode)
    var n := int(item.size)
    var first: Array[Image] = []
    var second: Array[Image] = []
    var pca := mode in ["ntc","pca","gate"]
    if pca:
        var d := folder if mode=="pca" else transcode(folder,item.id)
        first.append(read_dds(d.path_join("map00.dds"),n,98))
        second.append(read_dds(d.path_join("map04.dds"),n,98))
    elif mode=="ref":
        var data := FileAccess.get_file_as_bytes(base.path_join("reference/%s/%d.bin" % [item.id,time]))
        first.append(Image.create_from_data(n,n,false,Image.FORMAT_RGBA8,data.slice(0,4*n*n)))
        second.append(Image.create_from_data(n,n,false,Image.FORMAT_RG8,data.slice(4*n*n)))
    else:
        for i in (5 if mode=="five" else 2):
            first.append(read_dds(folder.path_join("a%d.dds"%i),n,98))
            second.append(read_dds(folder.path_join("b%d.dds"%i),n,80 if item.ts else 83))
    mat.set_shader_parameter("primary_maps",array_texture(first))
    mat.set_shader_parameter("secondary_maps",array_texture(second))
    if mode not in ["ends","ref"]:
        mat.set_shader_parameter("timeline",lookup(folder.path_join("curve.bin"),pca,mode=="gate"))
    if mode=="gate":
        mat.set_shader_parameter("response",gate_params(folder.path_join("gates.bin")))
    mat.set_shader_parameter("staf",int(item.ts))
    return mat
