import { Play } from "lucide-react"
import type { Tutorial } from "../services/waste"

const videoLanguage = { hi: "Hindi", bn: "Bengali", en: "English" }

export function CompostLifecycle({ reference }: { reference: boolean }) {
  return <div className="waste-lifecycle">
    <h3>{reference ? "Compost lifecycle for a future batch" : "Compost lifecycle"}</h3>
    <ol>
      <li><strong>Check and separate.</strong> Set aside only suitable ingredients.</li>
      <li><strong>Build the pile.</strong> Combine dry material and fresh scraps in an appropriate bin.</li>
      <li><strong>Maintain the pile.</strong> Keep it damp and turn it periodically for airflow.</li>
      <li><strong>Let it finish.</strong> Allow it to cure after it stops heating after mixing and visible scraps break down.</li>
    </ol>
    <p className="muted">This is a reference checklist. Record reuse in the journal when it actually happens.</p>
  </div>
}

export function CompostVideos({ material, videos }: { material: string; videos: Tutorial[] }) {
  return (
    <div className="waste-video-list">
      <p className="muted">Video guides for {material.toLowerCase()}. These cover the material category and may show a different crop.</p>
      {videos.map(video => <a key={video.id} className="waste-video-link" href={`https://www.youtube.com/watch?v=${video.id}`} target="_blank" rel="noreferrer">
        <span className="waste-video-thumbnail">
          <img src={`https://i.ytimg.com/vi/${video.id}/hqdefault.jpg`} alt="" width={480} height={270}
            loading="lazy" referrerPolicy="no-referrer" onError={event => { event.currentTarget.hidden = true }} />
          <Play size={24} aria-hidden="true" />
        </span>
        <span><strong lang={video.language}>{video.title}</strong><br />Watch on YouTube · {videoLanguage[video.language]}</span>
      </a>)}
    </div>
  )
}
