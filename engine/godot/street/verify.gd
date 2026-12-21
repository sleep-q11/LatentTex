extends RefCounted

func draw(_lab,n:=5):
    for i in n: await RenderingServer.frame_post_draw

func shot(lab,path):
    await draw(lab)
    var image:Image=lab.get_viewport().get_texture().get_image()
    image.save_png(path+".png")

func run(lab,dest:String):
    var rs:=RenderingServer
    var vp:Viewport=lab.get_viewport()
    rs.viewport_set_measure_render_time(vp.get_viewport_rid(),true)
    await draw(lab,45)
    if "--bench" in lab.args:
        var trials:=[]
        for rep in 3:
            for key in (["rain","wet","sweep","dry"] if rep%2==0 else ["dry","sweep","wet","rain"]):
                lab.scrub(1. if key=="dry" else .02)
                if key=="rain": lab.toggle_rain()
                if key=="sweep": lab.toggle_play()
                for i in 70:
                    lab.advance(1./60.)
                    await draw(lab,1)
                var times:=[]
                var start:=Time.get_ticks_usec()
                for i in 180:
                    lab.advance(1./60.)
                    await draw(lab,1)
                    times.append(rs.viewport_get_measured_render_time_gpu(vp.get_viewport_rid()))
                var seconds:float=(Time.get_ticks_usec()-start)*.000001
                trials.append({"round":rep,"condition":key,"seconds":seconds,"gpu_ms":times})
                print(key," ",rep,"  ",180./seconds)
        await shot(lab,dest.path_join("sample"))
        var meta:={"trials":trials,"engine":Engine.get_version_info().string,
                   "device":rs.get_video_adapter_name(),"driver":rs.get_current_rendering_driver_name(),
                   "renderer":rs.get_current_rendering_method(),"size":[vp.size.x,vp.size.y],
                   "payload":lab.loader.payload_bytes}
        FileAccess.open(dest.path_join("timings.json"),FileAccess.WRITE).store_string(JSON.stringify(meta))
    elif "--record" in lab.args:
        lab.hud.visible=false
        lab.intro=0.
        for i in 161:
            if i==28: lab.toggle_play()
            if i<42: lab.advance(.05)
            else: lab.scrub(lerpf(.7/32.,1.,float(i-41)/119.))
            await draw(lab,2)
            var image:Image=vp.get_texture().get_image()
            image.convert(Image.FORMAT_RGB8)
            FileAccess.open(dest.path_join("%03d.rgb"%i),FileAccess.WRITE).store_buffer(image.get_data())
        FileAccess.open(dest.path_join("size.json"),FileAccess.WRITE).store_string(JSON.stringify([vp.size.x,vp.size.y]))
    else:
        lab.advance(.52)
        await shot(lab,dest.path_join("rain"))
        lab.intro=0.
        lab.toggle_play()
        lab.advance(3.)
        lab.advance(1.6)
        await shot(lab,dest.path_join("street"))
        lab.scrub(.21)
        for i in range(1,5):
            lab.set_view(i)
            await shot(lab,dest.path_join("view%d"%i))
        lab.set_view(0)
        lab.scrub(1.)
        await shot(lab,dest.path_join("dry"))
        lab.set_daylight(.22)
        lab.toggle_film()
        lab.hud.visible=false
        for i in range(1,5):
            lab.set_view(i)
            for phase in ["wet","mid","ends","dry"]:
                lab.scrub({"wet":0.,"mid":.32,"ends":.32,"dry":1.}[phase] if i!=4 else
                          {"wet":0.,"mid":.81,"ends":.81,"dry":1.}[phase])
                if phase=="ends" or phase=="dry": lab.toggle_response()
                await shot(lab,dest.path_join("isolated%d_%s"%[i,phase]))
        lab.set_view(0)
        lab.toggle_light()
        lab.toggle_film()
        lab.toggle_rain()
        lab.advance(1.)
        await shot(lab,dest.path_join("restart"))
